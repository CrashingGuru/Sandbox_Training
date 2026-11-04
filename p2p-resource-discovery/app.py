"""
P2P Resource Discovery System
Based on ITU-T Y.3176 Model_Discovery_Poll and Model_Discovery_Async_Update APIs
Generalized for models, datasets, and agents.
"""

import json
import os
import httpx
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Optional
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel


# ── Configuration ──────────────────────────────────────────────

PEER_ID = os.getenv("PEER_ID", "peer-ch")
PEER_COUNTRY = os.getenv("PEER_COUNTRY", "Switzerland")
PEER_PORT = int(os.getenv("PEER_PORT", "8001"))
DATA_DIR = Path(os.getenv("DATA_DIR", "/data"))

RESOURCES_FILE = DATA_DIR / "resources.json"
PEERS_FILE = DATA_DIR / "peers.json"


# ── Data Models ────────────────────────────────────────────────

class ResourceType(str, Enum):
    model = "model"
    dataset = "dataset"
    agent = "agent"


class UpdateType(str, Enum):
    add = "add"
    update = "update"
    delete = "delete"


class ResourceMetadata(BaseModel):
    resource_id: str
    name: str
    version: str
    tag: ResourceType
    description: str
    source_url: str


class DiscoveryScope(BaseModel):
    """Filter criteria for resource_discovery_poll."""
    tag: Optional[ResourceType] = None
    name_contains: Optional[str] = None


class PollRequest(BaseModel):
    """Request body for resource_discovery_poll."""
    requester_id: str
    scope: Optional[DiscoveryScope] = None


class PollResponse(BaseModel):
    """Response for resource_discovery_poll."""
    provider_id: str
    provider_country: str
    resources: list[ResourceMetadata]
    timestamp: str


class AsyncUpdateNotification(BaseModel):
    """Notification body for resource_discovery_async_update."""
    source_peer_id: str
    source_country: str
    update_type: UpdateType
    resource: ResourceMetadata
    timestamp: str


class AsyncUpdateAck(BaseModel):
    """Acknowledgement for async update."""
    receiver_id: str
    status: str
    message: str


class PeerInfo(BaseModel):
    peer_id: str
    country: str
    url: str


# ── Storage helpers ────────────────────────────────────────────

def load_resources() -> list[dict]:
    if RESOURCES_FILE.exists():
        return json.loads(RESOURCES_FILE.read_text())
    return []


def save_resources(resources: list[dict]):
    RESOURCES_FILE.write_text(json.dumps(resources, indent=2))


def load_peers() -> list[dict]:
    if PEERS_FILE.exists():
        return json.loads(PEERS_FILE.read_text())
    return []


# ── App setup ──────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Ensure data files exist on startup
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if not RESOURCES_FILE.exists():
        save_resources([])
    if not PEERS_FILE.exists():
        PEERS_FILE.write_text("[]")
    print(f"Peer '{PEER_ID}' ({PEER_COUNTRY}) started on port {PEER_PORT}")
    print(f"Known peers: {[p['peer_id'] for p in load_peers()]}")
    yield


app = FastAPI(
    title=f"P2P Resource Discovery — {PEER_ID}",
    description=(
        f"Peer node '{PEER_ID}' in {PEER_COUNTRY}. "
        "Implements resource_discovery_poll (pull) and "
        "resource_discovery_async_update (push) per ITU-T Y.3176."
    ),
    version="1.0.0",
    lifespan=lifespan,
)


# ── API 1: resource_discovery_poll (Req-Resp) ─────────────────
# Caller (P1) asks this peer (P2) for its resource catalogue.

@app.post("/api/v1/resource_discovery_poll", response_model=PollResponse)
async def resource_discovery_poll(req: PollRequest):
    """
    Pull-based discovery: the requester polls this peer for
    available resources, optionally filtered by scope.
    Maps to Y.3176 Model_Discovery_Poll (RP-12 / RP-15).
    """
    resources = load_resources()
    results = resources

    if req.scope:
        if req.scope.tag:
            results = [r for r in results if r["tag"] == req.scope.tag.value]
        if req.scope.name_contains:
            q = req.scope.name_contains.lower()
            results = [r for r in results if q in r["name"].lower()]

    return PollResponse(
        provider_id=PEER_ID,
        provider_country=PEER_COUNTRY,
        resources=[ResourceMetadata(**r) for r in results],
        timestamp=datetime.now(timezone.utc).isoformat(),
    )


# ── API 2: resource_discovery_async_update (Notification) ─────
# Another peer (P2) pushes an update notification to this peer (P1).

@app.post("/api/v1/resource_discovery_async_update", response_model=AsyncUpdateAck)
async def resource_discovery_async_update(notification: AsyncUpdateNotification):
    """
    Push-based notification: a remote peer tells this peer about
    a new, updated, or deleted resource in its catalogue.
    Maps to Y.3176 Model_Discovery_Async_Update (RP-12 / RP-15).
    """
    print(
        f"[{PEER_ID}] Received {notification.update_type.value} "
        f"from {notification.source_peer_id}: "
        f"{notification.resource.name} v{notification.resource.version}"
    )

    # In a full system this would update a local cache of remote
    # resources. For this demo we just log and acknowledge.
    return AsyncUpdateAck(
        receiver_id=PEER_ID,
        status="accepted",
        message=(
            f"Notification received: {notification.update_type.value} "
            f"'{notification.resource.name}' from {notification.source_peer_id}"
        ),
    )


# ── Local management endpoints ────────────────────────────────

@app.get("/api/v1/resources", response_model=list[ResourceMetadata])
async def list_resources(tag: Optional[ResourceType] = None):
    """List this peer's own resources (local management)."""
    resources = load_resources()
    if tag:
        resources = [r for r in resources if r["tag"] == tag.value]
    return [ResourceMetadata(**r) for r in resources]


@app.post("/api/v1/resources", response_model=ResourceMetadata, status_code=201)
async def add_resource(resource: ResourceMetadata):
    """
    Add a resource to this peer's catalogue and notify all
    connected peers via async_update.
    """
    resources = load_resources()

    # Check for duplicate
    if any(r["resource_id"] == resource.resource_id for r in resources):
        raise HTTPException(400, f"Resource '{resource.resource_id}' already exists")

    resources.append(resource.model_dump())
    save_resources(resources)

    # Notify all peers
    await _notify_peers(UpdateType.add, resource)

    return resource


@app.delete("/api/v1/resources/{resource_id}")
async def delete_resource(resource_id: str):
    """Remove a resource and notify peers."""
    resources = load_resources()
    resource = next((r for r in resources if r["resource_id"] == resource_id), None)
    if not resource:
        raise HTTPException(404, f"Resource '{resource_id}' not found")

    resources = [r for r in resources if r["resource_id"] != resource_id]
    save_resources(resources)

    await _notify_peers(UpdateType.delete, ResourceMetadata(**resource))

    return {"status": "deleted", "resource_id": resource_id}


@app.get("/api/v1/peers", response_model=list[PeerInfo])
async def list_peers():
    """List connected peers."""
    return [PeerInfo(**p) for p in load_peers()]


@app.get("/api/v1/status")
async def status():
    """Health check and peer info."""
    return {
        "peer_id": PEER_ID,
        "country": PEER_COUNTRY,
        "port": PEER_PORT,
        "resource_count": len(load_resources()),
        "peer_count": len(load_peers()),
    }


# ── Helper: fan-out notifications ─────────────────────────────

async def _notify_peers(update_type: UpdateType, resource: ResourceMetadata):
    """Send async_update notification to all known peers."""
    peers = load_peers()
    notification = AsyncUpdateNotification(
        source_peer_id=PEER_ID,
        source_country=PEER_COUNTRY,
        update_type=update_type,
        resource=resource,
        timestamp=datetime.now(timezone.utc).isoformat(),
    )

    async with httpx.AsyncClient(timeout=5.0) as client:
        for peer in peers:
            url = f"{peer['url']}/api/v1/resource_discovery_async_update"
            try:
                resp = await client.post(url, json=notification.model_dump())
                print(f"[{PEER_ID}] Notified {peer['peer_id']}: {resp.status_code}")
            except Exception as e:
                print(f"[{PEER_ID}] Failed to notify {peer['peer_id']}: {e}")
