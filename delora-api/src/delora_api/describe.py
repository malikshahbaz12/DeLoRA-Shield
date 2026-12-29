"""What the API's description says about every route at once, because one place does it for all."""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI

from delora_api.bodies import TOO_LARGE
from delora_api.problems import PROBLEM_MEDIA_TYPE


def describe_refusals(app: FastAPI) -> None:
    make = app.openapi

    def openapi() -> dict[str, Any]:
        if app.openapi_schema is None:
            doc = make()
            problem = {"schema": {"$ref": "#/components/schemas/Problem"}}
            for operations in doc["paths"].values():
                for op in operations.values():
                    if "requestBody" in op:
                        op["responses"].setdefault(
                            "413",
                            {
                                "description": f"Too large: {TOO_LARGE} (too-large).",
                                "content": {PROBLEM_MEDIA_TYPE: problem},
                            },
                        )
        return make()  # the same document, kept by FastAPI

    app.openapi = openapi  # type: ignore[method-assign]
