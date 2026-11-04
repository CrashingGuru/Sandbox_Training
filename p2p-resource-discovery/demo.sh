#!/bin/bash
# P2P Resource Discovery Demo Script
# Run after: docker-compose up -d --build
#
# Exercises both APIs across all three peers.

BASE_CH="http://localhost:8001"
BASE_KE="http://localhost:8002"
BASE_IN="http://localhost:8003"

echo "=========================================="
echo " P2P Resource Discovery — Demo"
echo "=========================================="
echo ""

# 1. Check all peers are running
echo "1. Health check — all peers"
echo "---"
for url in $BASE_CH $BASE_KE $BASE_IN; do
  echo "  $(curl -s $url/api/v1/status | python3 -m json.tool 2>/dev/null || echo "OFFLINE: $url")"
done
echo ""

# 2. Poll: Switzerland asks Kenya for all resources
echo "2. POLL: Switzerland → Kenya (all resources)"
echo "---"
curl -s -X POST "$BASE_KE/api/v1/resource_discovery_poll" \
  -H "Content-Type: application/json" \
  -d '{"requester_id": "peer-ch"}' | python3 -m json.tool
echo ""

# 3. Poll: Kenya asks India for models only
echo "3. POLL: Kenya → India (models only)"
echo "---"
curl -s -X POST "$BASE_IN/api/v1/resource_discovery_poll" \
  -H "Content-Type: application/json" \
  -d '{"requester_id": "peer-ke", "scope": {"tag": "model"}}' | python3 -m json.tool
echo ""

# 4. Poll: India asks Switzerland for datasets
echo "4. POLL: India → Switzerland (datasets only)"
echo "---"
curl -s -X POST "$BASE_CH/api/v1/resource_discovery_poll" \
  -H "Content-Type: application/json" \
  -d '{"requester_id": "peer-in", "scope": {"tag": "dataset"}}' | python3 -m json.tool
echo ""

# 5. Add a new resource to Kenya → triggers async notifications to CH and IN
echo "5. ADD resource to Kenya (triggers async_update to CH and IN)"
echo "---"
curl -s -X POST "$BASE_KE/api/v1/resources" \
  -H "Content-Type: application/json" \
  -d '{
    "resource_id": "ke-dataset-002",
    "name": "East Africa 5G Coverage Dataset",
    "version": "1.0.0",
    "tag": "dataset",
    "description": "5G rollout coverage maps for Kenya, Tanzania, Uganda 2024-2025",
    "source_url": "https://example.ke/datasets/ea-5g-coverage"
  }' | python3 -m json.tool
echo ""
echo "  → Check docker logs for async_update notifications:"
echo "     docker-compose logs --tail=5 peer-ch peer-in"
echo ""

# 6. Poll Kenya again to confirm the new resource appears
echo "6. POLL: Switzerland → Kenya (verify new resource)"
echo "---"
curl -s -X POST "$BASE_KE/api/v1/resource_discovery_poll" \
  -H "Content-Type: application/json" \
  -d '{"requester_id": "peer-ch", "scope": {"tag": "dataset"}}' | python3 -m json.tool
echo ""

# 7. Delete a resource from Kenya → triggers async notification
echo "7. DELETE resource from Kenya (triggers async_update)"
echo "---"
curl -s -X DELETE "$BASE_KE/api/v1/resources/ke-dataset-002" | python3 -m json.tool
echo ""

echo "=========================================="
echo " Demo complete. Swagger UI available at:"
echo "   Switzerland: $BASE_CH/docs"
echo "   Kenya:       $BASE_KE/docs"
echo "   India:       $BASE_IN/docs"
echo "=========================================="
