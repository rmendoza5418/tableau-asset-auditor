"""
Tableau REST API client wrapper.

Wraps tableauserverclient (TSC) with convenience methods and rate-limit handling.
All pagination is handled internally — callers get complete lists.
"""

from __future__ import annotations

import logging
import time
from typing import Generator, TypeVar

import tableauserverclient as TSC

logger = logging.getLogger(__name__)
T = TypeVar("T")

PAGE_SIZE = 1000
RATE_LIMIT_SLEEP = 0.1  # seconds between paginated requests


class TableauClient:
    """
    Authenticated Tableau REST API client.

    Usage:
        client = TableauClient.from_config(config)
        workbooks = client.get_all_workbooks()
    """

    def __init__(self, server: TSC.Server, auth_token: str, site_id: str):
        self._server = server
        self._auth_token = auth_token
        self._site_id = site_id

    @classmethod
    def from_config(cls, config: dict) -> "TableauClient":
        """Authenticate using a Personal Access Token and return a connected client."""
        server_cfg = config["server"]
        tableau_auth = TSC.PersonalAccessTokenAuth(
            token_name=server_cfg["token_name"],
            personal_access_token=server_cfg["token_value"],
            site_id=server_cfg.get("site", ""),
        )
        server = TSC.Server(
            server_cfg["url"],
            use_server_version=False,
        )
        server.version = server_cfg.get("api_version", "3.19")

        logger.info(f"Authenticating to {server_cfg['url']}...")
        server.auth.sign_in(tableau_auth)
        logger.info("Authentication successful.")

        return cls(server, server.auth_token, server.site_id)

    def sign_out(self):
        self._server.auth.sign_out()
        logger.info("Signed out.")

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.sign_out()

    # ------------------------------------------------------------------ #
    # Workbooks
    # ------------------------------------------------------------------ #

    def get_all_workbooks(self) -> list[TSC.WorkbookItem]:
        """Return all workbooks on the site with usage stats populated."""
        req = TSC.RequestOptions(pagesize=PAGE_SIZE)
        workbooks = []
        for wb in self._paginate(self._server.workbooks, req):
            self._server.workbooks.populate_views(wb)
            self._server.workbooks.populate_connections(wb)
            workbooks.append(wb)
            time.sleep(RATE_LIMIT_SLEEP)
        logger.info(f"Retrieved {len(workbooks)} workbooks.")
        return workbooks

    def get_workbook_usage(self, workbook_id: str) -> dict:
        """Fetch view count and last-accessed for a specific workbook."""
        wb = self._server.workbooks.get_by_id(workbook_id)
        return {
            "view_count": getattr(wb, "view_count", None),
            "last_accessed": getattr(wb, "updated_at", None),
        }

    # ------------------------------------------------------------------ #
    # Data Sources
    # ------------------------------------------------------------------ #

    def get_all_datasources(self) -> list[TSC.DatasourceItem]:
        """Return all published data sources."""
        req = TSC.RequestOptions(pagesize=PAGE_SIZE)
        datasources = list(self._paginate(self._server.datasources, req))
        logger.info(f"Retrieved {len(datasources)} data sources.")
        return datasources

    def get_datasource_refresh_history(self, ds_id: str, limit: int = 5) -> list[dict]:
        """Return the N most recent refresh job results for a data source extract."""
        try:
            req = TSC.RequestOptions(pagesize=limit)
            jobs, _ = self._server.jobs.get(req)
            relevant = [
                {
                    "job_id": j.id,
                    "status": j.status,
                    "created_at": j.created_at,
                    "finished_at": j.finished_at,
                }
                for j in jobs
                if hasattr(j, "datasource_id") and j.datasource_id == ds_id
            ]
            return relevant[:limit]
        except Exception as e:
            logger.warning(f"Could not fetch refresh history for {ds_id}: {e}")
            return []

    # ------------------------------------------------------------------ #
    # Users & Groups
    # ------------------------------------------------------------------ #

    def get_all_users(self) -> list[TSC.UserItem]:
        req = TSC.RequestOptions(pagesize=PAGE_SIZE)
        users = list(self._paginate(self._server.users, req))
        logger.info(f"Retrieved {len(users)} users.")
        return users

    def get_all_groups(self) -> list[TSC.GroupItem]:
        req = TSC.RequestOptions(pagesize=PAGE_SIZE)
        groups = list(self._paginate(self._server.groups, req))
        return groups

    # ------------------------------------------------------------------ #
    # Projects
    # ------------------------------------------------------------------ #

    def get_all_projects(self) -> list[TSC.ProjectItem]:
        req = TSC.RequestOptions(pagesize=PAGE_SIZE)
        return list(self._paginate(self._server.projects, req))

    # ------------------------------------------------------------------ #
    # Internals
    # ------------------------------------------------------------------ #

    def _paginate(self, endpoint, req: TSC.RequestOptions) -> Generator:
        """Generic paginator — yields items across all pages."""
        req.page_number = 1
        while True:
            items, pagination = endpoint.get(req)
            yield from items
            if req.page_number * req.page_size >= pagination.total_available:
                break
            req.page_number += 1
            time.sleep(RATE_LIMIT_SLEEP)
