"""Shared helpers for the security and chaos tests. `bust(ID)` marks a test that proves a confirmed finding of docs/BUST_REPORT.md: it asserts the
SECURE behaviour, so it fails while the bug exists (expected failure) and the strict mark turns it into a loud failure the day the bug is fixed
(remove the mark then). Synthetic data only."""
import re

import pytest
from fastapi.routing import APIRoute

from app.core.permissions import get_current_user
from app.main import app
from tests.conftest import PASSWORD, login


def bust(finding_id: str):
    return pytest.mark.xfail(strict=True, reason=f"{finding_id}: confirmed finding, see docs/BUST_REPORT.md")


def intended_roles(route: APIRoute):
    """(public, roles): roles is None when any logged-in role may call it, else the set named by require_roles(...)."""
    state = {"public": True, "roles": None}

    def walk(dep):
        call = dep.call
        if call is get_current_user:
            state["public"] = False
        if getattr(call, "__qualname__", "").startswith("require_roles.<locals>.checker"):
            state["public"] = False
            for cell in call.__closure__ or []:
                if isinstance(cell.cell_contents, tuple):
                    state["roles"] = set(cell.cell_contents)
        if getattr(call, "__qualname__", "").startswith("require_permission.<locals>.checker"):
            # an endpoint guarded by permissions: the login roles whose default hospital role holds one of them are the intended callers
            from app.services.access_service import BASE_ROLE, ROLES
            state["public"] = False
            for cell in call.__closure__ or []:
                if isinstance(cell.cell_contents, tuple):
                    needed = set(cell.cell_contents)
                    state["roles"] = (state["roles"] or set()) | {login for login, base in BASE_ROLE.items() if needed & set(ROLES[base][2])}
        for sub in dep.dependencies:
            walk(sub)

    walk(route.dependant)
    return state["public"], state["roles"]


def operations():
    """Every (route, method) of the application. The routers are taken from the application itself (every router that main.py includes), so a router added later is covered
    automatically: nothing here has to be edited, and nothing can be forgotten. (Newer FastAPI wraps included routers, so the original router is read.)"""
    from app.main import app, health_check
    routers = [r.original_router for r in app.routes if type(r).__name__ == "_IncludedRouter"]
    assert routers, "no included routers found: the FastAPI version changed how routers are kept"
    for router in routers:
        for route in router.routes:
            if isinstance(route, APIRoute):
                for method in sorted(route.methods - {"HEAD", "OPTIONS"}):
                    yield route, method
    for route in app.routes:
        if isinstance(route, APIRoute) and route.endpoint is health_check:
            yield route, "GET"


def fill(path: str, value: str = "1") -> str:
    return re.sub(r"\{[^}]+\}", value, path)


def all_actors(client, world):
    """Headers for every role, plus none."""
    client.post("/api/admin/lab-staff", headers=world.admin, json={"email": "lab@hospital.example.com", "full_name": "Lab Person", "password": PASSWORD})
    client.post("/api/admin/doctors", headers=world.admin, json={"email": "intern@hospital.example.com", "full_name": "Intern Person", "password": PASSWORD,
                                                                "department_id": world.department_id, "grade": "INTERN", "supervisor_id": world.doctor_id})
    client.post("/api/admin/nurses", headers=world.admin, json={"email": "nurse@hospital.example.com", "full_name": "Nurse Person", "password": PASSWORD})
    client.post("/api/admin/radiology-staff", headers=world.admin, json={"email": "rad@hospital.example.com", "full_name": "Radiology Person", "password": PASSWORD, "staff_type": "RADIOLOGIST"})
    return {"none": {}, "ADMIN": world.admin, "DOCTOR": world.doctor, "EMPLOYEE": world.employee, "PATIENT": world.patient, "PHARMACY": world.pharmacy,
            "LAB": login(client, "lab@hospital.example.com"), "INTERN": login(client, "intern@hospital.example.com"), "NURSE": login(client, "nurse@hospital.example.com"), "RADIOLOGY": login(client, "rad@hospital.example.com")}
