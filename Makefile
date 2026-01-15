up:
	docker compose up -d --build

down:
	docker compose down -v

logs:
	docker compose logs -f api

test:
	curl -s http://localhost:8000/health/live
	curl -s http://localhost:8000/health/ready
	curl -s http://localhost:8000/messages
	curl -s http://localhost:8000/stats
	curl -s "http://localhost:8000/metrics" | head

test-webhook-invalid:
	test-webhook-invalid:
    curl -s -X POST "http://localhost:8000/webhook" \
    -H "Content-Type: application/json" \
    -H "X-Signature: wrong_sig" \
    -d '{"message_id":"test-invalid","from":"+91","to":"+1","ts":"2025-01-15T10:00:00Z","text":"test"}' \
    -w "Status: %{http_code}\n"


test-webhook-valid:
	test-webhook-valid:
    echo '{"message_id":"test-make","from":"+919876543210","to":"+14155550100","ts":"2025-01-15T14:00:00Z","text":"make"}' > body.json && \
    SIG=$$(python3 -c "import hmac,hashlib;secret=b'testsecret';body=open('body.json','rb').read();print(hmac.new(secret,body,hashlib.sha256).hexdigest())") && \
    curl -s -X POST "http://localhost:8000/webhook" \
    -H "Content-Type: application/json" \
    -H "X-Signature: $$SIG" \
    --data-binary @body.json \
    -w "Status: %{http_code}\n" && \
    rm -f body.json


