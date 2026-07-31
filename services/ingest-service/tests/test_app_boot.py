def test_app_imports_without_circular_import_error():
    from src.main import app

    assert app is not None

    # Collect all route paths, including nested ones from included routers
    route_paths = set()
    for route in app.router.routes:
        path = getattr(route, "path", None)
        if path:
            route_paths.add(path)
        # Also check nested routes in included routers
        if type(route).__name__ == "_IncludedRouter" and hasattr(route, "original_router"):
            for nested_route in route.original_router.routes:
                nested_path = getattr(nested_route, "path", None)
                if nested_path:
                    route_paths.add(nested_path)

    assert "/api/kg/ingest" in route_paths, f"Expected '/api/kg/ingest' in {route_paths}"
    assert "/api/kg/chat" not in route_paths, (
        f"ingest-service must not expose chat routes, found in {route_paths}"
    )
