"""
API Views for the Fuel Route API.
Provides route planning endpoints and system health verification.
"""

import logging
from django.core.cache import cache
from django.http import HttpResponse
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import FuelStation
from .serializers import (
    ErrorResponseSerializer,
    RouteRequestSerializer,
    RouteResponseSerializer,
)
from .services import ors
from .services.route_planner import RoutePlanningService

logger = logging.getLogger(__name__)


class FuelRouteView(APIView):
    """
    Compute driving route and cost-optimal fuel stops across the contiguous USA.
    Accepts place names, full addresses, or 'lat,lng' coordinate strings.
    """

    @extend_schema(
        summary="Plan Route & Optimal Fuel Stops (GET)",
        description=(
            "Compute driving route and cost-optimal fuel stops using query parameters. "
            "Example: `/api/route/?start=Los+Angeles,+CA&finish=New+York,+NY`"
        ),
        parameters=[
            OpenApiParameter(
                name="start",
                description="Starting US location (address, city/state, or 'lat,lng').",
                required=True,
                type=str,
            ),
            OpenApiParameter(
                name="finish",
                description="Destination US location (address, city/state, or 'lat,lng').",
                required=True,
                type=str,
            ),
        ],
        responses={
            200: RouteResponseSerializer,
            400: ErrorResponseSerializer,
            422: ErrorResponseSerializer,
            502: ErrorResponseSerializer,
        },
    )
    def get(self, request):
        return self._handle(request.query_params)

    @extend_schema(
        summary="Plan Route & Optimal Fuel Stops (POST)",
        description=(
            "Compute driving route and cost-optimal fuel stops using a JSON body. "
            "Example: `{\"start\": \"Chicago, IL\", \"finish\": \"Denver, CO\"}`"
        ),
        request=RouteRequestSerializer,
        responses={
            200: RouteResponseSerializer,
            400: ErrorResponseSerializer,
            422: ErrorResponseSerializer,
            502: ErrorResponseSerializer,
        },
    )
    def post(self, request):
        return self._handle(request.data)

    def _handle(self, data):
        serializer = RouteRequestSerializer(data=data)
        serializer.is_valid(raise_exception=True)

        start = serializer.validated_data["start"]
        finish = serializer.validated_data["finish"]

        result = RoutePlanningService.plan(start, finish)
        return Response(result, status=status.HTTP_200_OK)


class HealthCheckView(APIView):
    """
    Service health check endpoint for monitoring, Docker, and container orchestrators.
    Verifies database connectivity, station data availability, and cache responsiveness.
    """

    @extend_schema(
        summary="Service Health Check",
        description="Verify service availability, database connectivity, and station indexing.",
        responses={
            200: {
                "type": "object",
                "properties": {
                    "status": {"type": "string", "example": "healthy"},
                    "database": {"type": "string", "example": "connected"},
                    "stations_indexed": {"type": "integer", "example": 6620},
                    "cache": {"type": "string", "example": "operational"},
                },
            },
            503: ErrorResponseSerializer,
        },
    )
    def get(self, request):
        health_data = {
            "status": "healthy",
            "database": "connected",
            "stations_indexed": 0,
            "cache": "operational",
        }

        # 1. Database check
        try:
            station_count = FuelStation.objects.count()
            health_data["stations_indexed"] = station_count
            if station_count == 0:
                health_data["database"] = "empty (run load_fuel_stations)"
        except Exception as e:
            logger.error("Health check database failure: %s", e)
            return Response(
                {"status": "unhealthy", "error": f"Database unavailable: {str(e)}"},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        # 2. Cache check
        try:
            test_key = "__health_probe__"
            cache.set(test_key, 1, timeout=10)
            if cache.get(test_key) != 1:
                health_data["cache"] = "degraded"
        except Exception as e:
            logger.warning("Health check cache probe warning: %s", e)
            health_data["cache"] = "unavailable"

        return Response(health_data, status=status.HTTP_200_OK)


def home_ui(request):
    """Serve a lightweight interactive web UI for the US Fuel Route Optimizer."""
    html = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <title>US Fuel Route Optimizer — Django REST API</title>
  <meta name="viewport" content="width=device-width,initial-scale=1" />
  <style>
    * { box-sizing: border-box; }
    body { font-family: system-ui, -apple-system, sans-serif; margin: 0; background: #0b1220; color: #e2e8f0; }
    main { max-width: 900px; margin: 2.5rem auto; padding: 0 1.25rem; }
    header { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: baseline; gap: 0.75rem; margin-bottom: 1.25rem; }
    h1 { margin: 0; font-size: 1.75rem; letter-spacing: -0.02em; }
    .links a { color: #38bdf8; text-decoration: none; font-size: 0.9rem; margin-left: 0.9rem; }
    .links a:hover { text-decoration: underline; }
    .card { background: #111c31; border: 1px solid #243554; border-radius: 14px; padding: 1.25rem; margin: 1rem 0; }
    .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 0.9rem; }
    label { display: block; font-size: 0.82rem; color: #94a3b8; margin-bottom: 0.35rem; }
    input { width: 100%; padding: 0.7rem 0.85rem; border-radius: 9px; border: 1px solid #334e7b; background: #0b1220; color: #f8fafc; font-size: 0.95rem; }
    .actions { display: flex; flex-wrap: wrap; gap: 0.6rem; margin-top: 1rem; align-items: center; }
    button { background: #0ea5e9; color: #04131c; border: none; padding: 0.7rem 1.25rem; border-radius: 9px; font-weight: 700; cursor: pointer; font-size: 0.92rem; }
    button:hover { background: #38bdf8; }
    button.preset { background: #1e2d4a; color: #cbd5e1; font-weight: 500; font-size: 0.82rem; padding: 0.45rem 0.8rem; }
    button.preset:hover { background: #2c4169; }
    .badge { display: inline-block; padding: 0.25rem 0.65rem; border-radius: 999px; font-size: 0.78rem; font-weight: 600; background: #1e293b; color: #94a3b8; }
    .badge.ok { background: #064e3b; color: #6ee7b7; }
    .badge.warn { background: #451a03; color: #fdba74; }
    .metrics { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 0.75rem; margin: 1rem 0; }
    .metric { background: #0b1220; border: 1px solid #243554; border-radius: 10px; padding: 0.85rem; }
    .metric small { color: #94a3b8; display: block; font-size: 0.75rem; }
    .metric strong { font-size: 1.25rem; color: #f8fafc; }
    table { width: 100%; border-collapse: collapse; margin-top: 0.75rem; font-size: 0.88rem; }
    th, td { text-align: left; padding: 0.55rem 0.5rem; border-bottom: 1px solid #1e2d4a; }
    th { color: #94a3b8; font-weight: 600; }
    pre { background: #0b1220; border: 1px solid #243554; border-radius: 10px; padding: 0.85rem; overflow-x: auto; font-size: 0.82rem; color: #cbd5e1; max-height: 300px; }
    .err { color: #fca5a5; }
  </style>
</head>
<body>
  <main>
    <header>
      <div>
        <h1>US Fuel Route Optimizer</h1>
        <p style="margin:0.25rem 0 0;color:#94a3b8;font-size:0.95rem">Django REST Framework · Optimal fuel-stop planning across the contiguous USA</p>
      </div>
      <div class="links">
        <a href="/api/docs/">Swagger Docs</a>
        <a href="/api/redoc/">ReDoc</a>
        <a href="/api/health/">Health</a>
        <a href="https://github.com/MuhdNaeem/Fuel-Route-API" target="_blank" rel="noopener noreferrer">GitHub</a>
      </div>
    </header>

    <div class="card">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:0.8rem">
        <span style="font-weight:600;font-size:0.95rem">Plan a Route</span>
        <span id="healthBadge" class="badge">Checking API...</span>
      </div>
      <div class="grid">
        <div>
          <label for="start">Start Location (US city/state or lat,lng)</label>
          <input id="start" value="Chicago, IL" placeholder="e.g. Los Angeles, CA" />
        </div>
        <div>
          <label for="finish">Destination (US city/state or lat,lng)</label>
          <input id="finish" value="Denver, CO" placeholder="e.g. New York, NY" />
        </div>
      </div>
      <div class="actions">
        <button id="planBtn" onclick="planRoute()">Optimize Fuel Stops</button>
        <button class="preset" onclick="setRoute('Los Angeles, CA','New York, NY')">LA → NYC</button>
        <button class="preset" onclick="setRoute('Chicago, IL','Denver, CO')">Chicago → Denver</button>
        <button class="preset" onclick="setRoute('Dallas, TX','Miami, FL')">Dallas → Miami</button>
      </div>
    </div>

    <div id="resultCard" class="card" style="display:none"></div>

    <p style="color:#64748b;font-size:0.8rem;margin-top:1.5rem">
      Note: Live driving routes require <code>ORS_API_KEY</code> (free OpenRouteService key) configured on the deployment host. If unset, the API responds cleanly with setup guidance.
    </p>
  </main>

  <script>
    function setRoute(s, f) {
      document.getElementById('start').value = s;
      document.getElementById('finish').value = f;
    }

    async function checkHealth() {
      const badge = document.getElementById('healthBadge');
      try {
        const res = await fetch('/api/health/');
        const data = await res.json();
        if (res.ok && data.status === 'healthy') {
          badge.className = 'badge ok';
          badge.textContent = `API Healthy · ${data.stations_indexed ?? 0} stations`;
        } else {
          badge.className = 'badge warn';
          badge.textContent = 'API Running (DB empty/initializing)';
        }
      } catch {
        badge.className = 'badge warn';
        badge.textContent = 'API Unreachable';
      }
    }

    async function planRoute() {
      const start = document.getElementById('start').value.trim();
      const finish = document.getElementById('finish').value.trim();
      const btn = document.getElementById('planBtn');
      const card = document.getElementById('resultCard');
      btn.disabled = true;
      btn.textContent = 'Calculating...';
      card.style.display = 'block';
      card.innerHTML = '<p style="color:#94a3b8">Contacting route optimization API...</p>';

      try {
        const res = await fetch(`/api/route/?start=${encodeURIComponent(start)}&finish=${encodeURIComponent(finish)}`);
        const data = await res.json();
        if (!res.ok) {
          card.innerHTML = `<h3 class="err" style="margin-top:0">API Response (HTTP ${res.status})</h3><pre>${JSON.stringify(data, null, 2)}</pre>`;
          return;
        }
        const stops = data.fuel_stops || data.stops || [];
        const rows = stops.map((st, idx) =>
          `<tr><td>${idx + 1}</td><td>${st.name || st.station_name || '-'}</td><td>${st.city || ''}${st.state ? ', ' + st.state : ''}</td><td>${st.price_per_gallon != null ? '$' + Number(st.price_per_gallon).toFixed(3) : '-'}</td><td>${st.gallons != null ? Number(st.gallons).toFixed(1) : '-'}</td><td>${st.cost != null ? '$' + Number(st.cost).toFixed(2) : '-'}</td></tr>`
        ).join('');
        card.innerHTML = `
          <h3 style="margin-top:0">${start} → ${finish}</h3>
          <div class="metrics">
            <div class="metric"><small>Total Distance</small><strong>${data.total_distance_miles != null ? Number(data.total_distance_miles).toFixed(1) + ' mi' : '-'}</strong></div>
            <div class="metric"><small>Total Fuel Cost</small><strong>${data.total_fuel_cost_usd != null ? '$' + Number(data.total_fuel_cost_usd).toFixed(2) : (data.total_cost != null ? '$' + Number(data.total_cost).toFixed(2) : '-')}</strong></div>
            <div class="metric"><small>Fuel Stops</small><strong>${stops.length}</strong></div>
          </div>
          ${rows ? `<table><thead><tr><th>#</th><th>Station</th><th>Location</th><th>Price/gal</th><th>Gallons</th><th>Cost</th></tr></thead><tbody>${rows}</tbody></table>` : ''}
          <details style="margin-top:1rem"><summary style="cursor:pointer;color:#7dd3fc;font-size:0.88rem">View Raw JSON Response</summary><pre>${JSON.stringify(data, null, 2)}</pre></details>
        `;
      } catch (e) {
        card.innerHTML = `<p class="err">Request failed: ${e.message}</p>`;
      } finally {
        btn.disabled = false;
        btn.textContent = 'Optimize Fuel Stops';
      }
    }

    checkHealth();
  </script>
</body>
</html>"""
    return HttpResponse(html)
