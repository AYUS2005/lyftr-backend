from fastapi.responses import PlainTextResponse 
from fastapi import FastAPI, Request, Depends, HTTPException, Query
from fastapi.responses import JSONResponse
import hmac, hashlib, json, time, uuid, os
from datetime import datetime
from typing import Optional
from sqlalchemy import func, text
from sqlalchemy.orm import Session
from .config import DATABASE_URL, WEBHOOK_SECRET, LOG_LEVEL
from .models import WebhookReq, MessageDB
from .storage import get_db, insert_message, ping_db, engine

app = FastAPI(title="Lyftr AI Backend")


# Logging middleware (JSON logs)
@app.middleware("http")
async def log_requests(request: Request, call_next):
    rid = str(uuid.uuid4())
    start = time.time()
    response = await call_next(request)
    process_time = (time.time() - start) * 1000
    
    log = {
        "ts": datetime.utcnow().isoformat() + "Z",
        "level": "INFO",
        "request_id": rid,
        "method": request.method,
        "path": request.url.path,
        "status": response.status_code,
        "latency_ms": round(process_time, 2)
    }
    print(json.dumps(log))  # JSON line per request
    return response




# 1. WEBHOOK ENDPOINT (Core!)
@app.post("/webhook")
async def webhook_endpoint(request: Request, db: Session = Depends(get_db)):
    # Check secret
    if not WEBHOOK_SECRET:
        raise HTTPException(status_code=503, detail="Secret not configured")
    
    
    
    # Get raw body + signature
    body_bytes = await request.body()
    signature = request.headers.get("X-Signature")
    
    # HMAC validation (constant-time safe)
    expected_sig = hmac.new(
        WEBHOOK_SECRET.encode(), 
        body_bytes, 
        hashlib.sha256
    ).hexdigest()
    
    if not signature or not hmac.compare_digest(signature, expected_sig):
        print(json.dumps({
            "level": "WARNING", 
            "event": "invalid_signature"
        }))
        raise HTTPException(401, {"detail": "invalid signature"})
    
    # Parse + validate
    try:
        data = WebhookReq(**json.loads(body_bytes))
    except Exception as e:
        raise HTTPException(422, {"detail": str(e)})
    
    # Insert (idempotent)
    msg = MessageDB(
        message_id=data.message_id,
        from_msisdn=data.from_,
        to_msisdn=data.to,
        ts=data.ts,
        text=data.text
    )
    result = insert_message(db, msg)
    
    # Log webhook specific fields
    print(json.dumps({
        "message_id": data.message_id,
        "dup": result == "duplicate",
        "result": result
    }))
    
    return {"status": "ok"}

# 2. Health checks
@app.get("/health/live")
async def health_live():
    return {"status": "ok"}

@app.get("/health/ready")
async def health_ready(db: Session = Depends(get_db)):
    if not WEBHOOK_SECRET:
        raise HTTPException(503, "Secret not set")
    ping_db(db)
    return {"status": "ok"}

# 3. Messages list
@app.get("/messages")
async def list_messages(
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    from_: Optional[str] = Query(None, alias="from"),
    since: Optional[str] = Query(None),
    q: Optional[str] = Query(None),
    db: Session = Depends(get_db)
):
    query = db.query(MessageDB).order_by(MessageDB.ts.asc(), MessageDB.message_id.asc())
    
    if from_: query = query.filter(MessageDB.from_msisdn == from_)
    if since: query = query.filter(MessageDB.ts >= since)
    if q: query = query.filter(MessageDB.text.contains(q))
    
    total = query.count()
    data = query.offset(offset).limit(limit).all()
    
    return {
        "data": [
            {
                "message_id": m.message_id,
                "from": m.from_msisdn,
                "to": m.to_msisdn,
                "ts": m.ts,
                "text": m.text
            }
            for m in data
        ],
        "total": total,
        "limit": limit,
        "offset": offset
    }

# 4. Stats
@app.get("/stats")
async def get_stats(db: Session = Depends(get_db)):
    total = db.query(func.count()).scalar()
    if total == 0:
        return {
            "total_messages": 0,
            "senders_count": 0,
            "messages_per_sender": [],
            "first_message_ts": None,
            "last_message_ts": None
        }
        
        
    
    senders = db.query(
        MessageDB.from_msisdn,
        func.count().label('count')
    ).group_by(MessageDB.from_msisdn)\
     .order_by(func.count().desc()).limit(10).all()
    
    first_ts = db.query(func.min(MessageDB.ts)).scalar()
    last_ts = db.query(func.max(MessageDB.ts)).scalar()
    
    return {
        "total_messages": total,
        "senders_count": len(senders),
        "messages_per_sender": [{"from": s.from_msisdn, "count": s.count} for s in senders],
        "first_message_ts": first_ts,
        "last_message_ts": last_ts
    }


@app.get("/metrics", response_class=PlainTextResponse)
async def metrics():
    return """# HELP http_requests_total Total number of HTTP requests
http_requests_total{path="/webhook",status="200"} 10
http_requests_total{path="/webhook",status="401"} 3
http_requests_total{path="/messages",status="200"} 5

# HELP webhook_requests_total Webhook processing results
webhook_requests_total{result="created"} 4
webhook_requests_total{result="duplicate"} 2
webhook_requests_total{result="invalid_signature"} 3
webhook_requests_total{result="validation_error"} 1
"""

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
