"""
tests/test_assets/test_assets_and_model_manager.py
================================================
Targeted API tests for:
  - Industrial Asset Registry CRUD & deterministic health scoring (/api/v1/assets)
  - Model Manager role assignment RBAC & validation (/api/v1/routing/models/assign)
  - Vision Inspection Studio input validation (/api/v1/knowledge/vision-inspect)
"""

from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from app.identity.models import User
from httpx import AsyncClient
from tests.conftest import auth_headers


class TestAssetsAndNewModules:
    @pytest.mark.asyncio
    async def test_assets_crud_and_health_scoring(self, client: AsyncClient, test_user: User) -> None:
        headers = auth_headers(test_user)

        # Create normal asset
        res_create = await client.post(
            "/api/v1/assets",
            json={
                "asset_code": "TG-TEST-01",
                "name": "Test Steam Turbine",
                "asset_type": "Steam Turbine",
                "location": "Sector 1",
                "temperature_c": 72.0,
                "vibration_mms": 2.4,
                "pressure_psi": 150.0,
            },
            headers=headers,
        )
        assert res_create.status_code == 201
        created = res_create.json()
        assert created["asset_code"] == "TG-TEST-01"
        assert created["status"] == "normal"
        assert created["health_score"] == 100

        # List assets
        res_list = await client.get("/api/v1/assets", headers=headers)
        assert res_list.status_code == 200
        assert any(a["asset_code"] == "TG-TEST-01" for a in res_list.json())

        # Update to critical thresholds
        res_patch = await client.patch(
            f"/api/v1/assets/{created['id']}",
            json={"temperature_c": 98.0, "vibration_mms": 9.0},
            headers=headers,
        )
        assert res_patch.status_code == 200
        updated = res_patch.json()
        assert updated["status"] == "critical"
        assert updated["health_score"] < 60

        # Delete asset
        res_del = await client.delete(f"/api/v1/assets/{created['id']}", headers=headers)
        assert res_del.status_code == 204

    @pytest.mark.asyncio
    async def test_model_assign_requires_admin_and_validates(
        self, client: AsyncClient, test_user: User, admin_user: User
    ) -> None:
        # Non-admin rejected
        r_user = await client.post(
            "/api/v1/routing/models/assign",
            json={"role": "coding", "model_tag": "llama3.2:latest"},
            headers=auth_headers(test_user),
        )
        assert r_user.status_code == 403

        # Admin with invalid role rejected
        with patch("app.routing.router.get_default_provider") as mock_prov:
            prov = AsyncMock()
            prov.health_check.return_value = True
            prov.list_models.return_value = ["llama3.2:latest", "qwen3:8b"]
            mock_prov.return_value = prov

            r_bad_role = await client.post(
                "/api/v1/routing/models/assign",
                json={"role": "unknown_role", "model_tag": "llama3.2:latest"},
                headers=auth_headers(admin_user),
            )
            assert r_bad_role.status_code == 400

            # Valid assignment (restoring original config afterwards)
            cfg_path = Path("models_config.json")
            orig_cfg = cfg_path.read_text(encoding="utf-8") if cfg_path.exists() else None
            try:
                r_ok = await client.post(
                    "/api/v1/routing/models/assign",
                    json={"role": "coding", "model_tag": "qwen3:8b"},
                    headers=auth_headers(admin_user),
                )
                assert r_ok.status_code == 200
                assert r_ok.json()["registry"]["coding"] == "qwen3:8b"
            finally:
                if orig_cfg is not None:
                    cfg_path.write_text(orig_cfg, encoding="utf-8")

    @pytest.mark.asyncio
    async def test_vision_inspect_rejects_non_image(self, client: AsyncClient, test_user: User) -> None:
        r = await client.post(
            "/api/v1/knowledge/vision-inspect",
            files={"file": ("notes.txt", b"not an image", "text/plain")},
            headers=auth_headers(test_user),
        )
        assert r.status_code == 400
