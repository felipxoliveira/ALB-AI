import time
import sqlite3
import subprocess
from pathlib import Path
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from contextlib import closing
import psutil
from fastapi import FastAPI, Query, HTTPException
from fastapi.responses import JSONResponse

app = FastAPI(title='ALB Monitoring API', version='2.0.0', docs_url=None, redoc_url=None, openapi_url=None)
DB = Path('/opt/alb-ai/monitoring/data/metrics.sqlite3')
TZ = ZoneInfo('America/Sao_Paulo')
PROVIDERS = ('Groq', 'Ollama')

@app.middleware('http')
async def no_cache(request, call_next):
    response = await call_next(request)
    response.headers['Cache-Control'] = 'no-store'
    return response

def gib(n):
    return round(n / 1024**3, 2)

@app.get('/health')
def health():
    return {'status': 'healthy', 'service': 'ALB Monitoring', 'version': '2.0.0'}

@app.get('/metrics')
def metrics():
    cpu = psutil.cpu_percent(interval=0.3, percpu=True)
    ram = psutil.virtual_memory()
    swap = psutil.swap_memory()
    disk = psutil.disk_usage('/')
    network = psutil.net_io_counters()
    load = psutil.getloadavg()
    return {'timestamp': int(time.time()), 'cpu': {'percent': round(sum(cpu)/len(cpu), 2), 'cores': psutil.cpu_count(), 'per_core': cpu}, 'memory': {'total_gib': gib(ram.total), 'used_gib': gib(ram.total-ram.available), 'available_gib': gib(ram.available), 'percent': ram.percent}, 'swap': {'total_gib': gib(swap.total), 'used_gib': gib(swap.used), 'percent': swap.percent}, 'disk': {'total_gib': gib(disk.total), 'used_gib': gib(disk.used), 'free_gib': gib(disk.free), 'percent': disk.percent}, 'network': {'sent_bytes': network.bytes_sent, 'received_bytes': network.bytes_recv}, 'system': {'uptime_seconds': int(time.time()-psutil.boot_time()), 'load_average': dict(zip(('1min','5min','15min'),load)), 'processes': len(psutil.pids())}}

def query(sql, params=()):
    try:
        with closing(sqlite3.connect(DB.as_uri()+'?mode=ro', uri=True, timeout=1)) as db:
            db.row_factory = sqlite3.Row
            return [dict(r) for r in db.execute(sql, params)]
    except sqlite3.Error:
        raise HTTPException(503, 'Banco de telemetria indisponivel')

def bounds(period):
    now = datetime.now(TZ)
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    if period == 'month':
        start = start.replace(day=1)
    return start, now

def summarize(period):
    start, now = bounds(period)
    rows = query('''SELECT provider, COUNT(*) AS requests, SUM(CASE WHEN status='ok' THEN 1 ELSE 0 END) AS successful, SUM(CASE WHEN status!='ok' THEN 1 ELSE 0 END) AS errors, SUM(input_tokens) AS input_tokens, SUM(output_tokens) AS output_tokens, SUM(total_tokens) AS total_tokens, SUM(CASE WHEN total_tokens IS NULL THEN 1 ELSE 0 END) AS unknown_usage, AVG(CASE WHEN status='ok' THEN latency_seconds END) AS avg_latency_seconds FROM usage_events WHERE created_at>=? AND created_at<=? GROUP BY provider''', (int(start.timestamp()), int(now.timestamp())))
    result = {p: {'provider': p, 'requests': 0, 'successful': 0, 'errors': 0, 'input_tokens': 0, 'output_tokens': 0, 'total_tokens': 0, 'unknown_usage': 0, 'avg_latency_seconds': None} for p in PROVIDERS}
    for r in rows:
        result[r['provider']] = r
    first = query('SELECT MIN(created_at) AS first_event FROM usage_events')[0]['first_event']
    return {'period': period, 'timezone': str(TZ), 'start': start.isoformat(), 'end': now.isoformat(), 'collection_started_at': first, 'providers': result}

@app.get('/usage/today')
def today():
    return summarize('today')

@app.get('/usage/month')
def month():
    return summarize('month')

@app.get('/usage/history')
def history(period: str = Query('today', regex='^(today|month)$')):
    start, now = bounds(period)
    step = timedelta(hours=1) if period=='today' else timedelta(days=1)
    fmt = '%Y-%m-%dT%H:00' if period=='today' else '%Y-%m-%d'
    buckets = {}
    cursor = start
    while cursor <= now:
        key = cursor.strftime(fmt)
        buckets[key] = {'label': key, **{p: {'tokens': 0, 'requests': 0, 'unknown_usage': 0} for p in PROVIDERS}}
        cursor += step
    for row in query('SELECT created_at, provider, total_tokens FROM usage_events WHERE created_at>=? AND created_at<=?', (int(start.timestamp()), int(now.timestamp()))):
        key = datetime.fromtimestamp(row['created_at'], TZ).strftime(fmt)
        p = row['provider']
        if key not in buckets or p not in PROVIDERS:
            continue
        b = buckets[key][p]
        b['requests'] += 1
        if row['total_tokens'] is None:
            b['unknown_usage'] += 1
        else:
            b['tokens'] += row['total_tokens']
    return {'period': period, 'timezone': str(TZ), 'points': list(buckets.values())}

@app.get('/processes')
def processes():
    # Two samples are needed for meaningful per-process CPU percentages.
    sampled = list(psutil.process_iter(['pid','name']))
    for p in sampled:
        try: p.cpu_percent(None)
        except (psutil.NoSuchProcess, psutil.AccessDenied): pass
    time.sleep(0.25)
    rows = []
    for p in sampled:
        try:
            rows.append({'pid': p.pid, 'name': p.name(), 'cpu_percent': round(p.cpu_percent(None),2), 'memory_mib': round(p.memory_info().rss/1024**2,2), 'memory_percent': round(p.memory_percent(),2)})
        except (psutil.NoSuchProcess, psutil.AccessDenied): pass
    return {'top_cpu': sorted(rows,key=lambda r:r['cpu_percent'],reverse=True)[:10], 'top_memory': sorted(rows,key=lambda r:r['memory_mib'],reverse=True)[:10], 'note': 'CPU por processo pode ultrapassar 100% em sistemas multicore; RSS pode incluir memoria compartilhada.'}

@app.get('/services')
def services():
    result = {}
    for unit in ('alb-ai','alb-monitoring','nginx','ollama','fail2ban'):
        try:
            proc = subprocess.run(['/usr/bin/systemctl','is-active',unit+'.service'],capture_output=True,text=True,timeout=2)
            result[unit] = proc.stdout.strip() or 'unknown'
        except (OSError, subprocess.TimeoutExpired):
            result[unit] = 'unknown'
    return {'services': result, 'note': 'Estado systemd, nao garante saude funcional.'}
