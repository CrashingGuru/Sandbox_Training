# P2P Resource Discovery System

A peer-to-peer resource discovery demo implementing ITU-T Y.3176 `Model_Discovery_Poll` and `Model_Discovery_Async_Update` APIs, generalized for **models**, **datasets**, and **agents**.

## Architecture

Each peer runs an identical **FastAPI** application configured via environment variables. Peers store metadata in `resources.json` (no database required) and know their neighbours via `peers.json`.

| Peer | Country | Port | Docker service |
|------|---------|------|----------------|
| peer-ch | Switzerland | 8001 | `peer-ch` |
| peer-ke | Kenya | 8002 | `peer-ke` |
| peer-in | India | 8003 | `peer-in` |

### Two APIs

1. **`resource_discovery_poll`** (POST) — Pull: Peer A asks Peer B "what resources do you have?", with optional filtering by type or name.

2. **`resource_discovery_async_update`** (POST) — Push: When a peer adds/updates/deletes a resource, it notifies all connected peers automatically.

### Resource Metadata

```json
{
  "resource_id": "ch-model-001",
  "name": "ITU Speech-to-Text v2",
  "version": "2.1.0",
  "tag": "model",
  "description": "Multilingual speech recognition model",
  "source_url": "https://example.ch/models/stt-v2"
}
```

`tag` can be `model`, `dataset`, or `agent`.

## Quick Start

```bash
# Build and start all 3 peers
docker-compose up -d --build

# Run the demo script
chmod +x demo.sh
./demo.sh

# Open Swagger UI
# Switzerland: http://localhost:8001/docs
# Kenya:       http://localhost:8002/docs
# India:       http://localhost:8003/docs

# Stop
docker-compose down
```

## Adding a New Peer

1. Create a folder under `peer-data/peer-xx/` with `resources.json` and `peers.json`.
2. Add entries for the new peer in the existing peers' `peers.json` files.
3. Add a new service block in `docker-compose.yml` following the existing pattern.

## File Structure

```
p2p-resource-discovery/
├── app.py                  # FastAPI application (shared by all peers)
├── requirements.txt
├── Dockerfile
├── docker-compose.yml      # 3-peer setup
├── demo.sh                 # Demo/test script
├── README.md
└── peer-data/
    ├── peer-ch/            # Switzerland
    │   ├── resources.json  # Local resource catalogue
    │   └── peers.json      # Known peers
    ├── peer-ke/            # Kenya
    │   ├── resources.json
    │   └── peers.json
    └── peer-in/            # India
        ├── resources.json
        └── peers.json
```

## API Reference

| Endpoint | Method | Purpose |
|----------|--------|---------|
| `/api/v1/resource_discovery_poll` | POST | Poll a peer for its resources |
| `/api/v1/resource_discovery_async_update` | POST | Receive update notification |
| `/api/v1/resources` | GET | List local resources |
| `/api/v1/resources` | POST | Add resource (+ notify peers) |
| `/api/v1/resources/{id}` | DELETE | Delete resource (+ notify peers) |
| `/api/v1/peers` | GET | List connected peers |
| `/api/v1/status` | GET | Health check |

## Mapping to ITU-T Y.3176

| This system | Y.3176 |
|-------------|--------|
| `resource_discovery_poll` | `Model_Discovery_Poll` (RP-12, RP-15) |
| `resource_discovery_async_update` | `Model_Discovery_Async_Update` (RP-12, RP-15) |
| `resource_id` | Model identifier |
| `resources.json` | Model metadata list |
| `tag` (model/dataset/agent) | Generalized from ML model |
| Peer-to-peer network | Internal ↔ External ML Marketplace |
