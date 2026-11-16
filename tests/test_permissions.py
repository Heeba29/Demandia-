from src.demandia.permissions import ALL_ACTIONS, can, permissions_for


def test_owner_can_everything():
    assert permissions_for("owner", None) == set(ALL_ACTIONS)


def test_admin_manages_but_does_not_own():
    for a in ("manage_data", "manage_team", "manage_keys", "read_orders", "read_segments", "export_segments"):
        assert can("admin", None, a)
    assert not can("admin", None, "manage_plan") and not can("admin", None, "manage_roles")


def test_buyer_sees_forecasts_and_orders_only():
    assert can("member", "acheteur", "read_forecast") and can("member", "acheteur", "read_orders")
    assert can("member", "acheteur", "export_orders")
    assert not can("member", "acheteur", "read_segments") and not can("member", "acheteur", "export_segments")


def test_sales_manager_exports_segments_only():
    assert can("member", "commercial", "read_segments") and can("member", "commercial", "export_segments")
    assert not can("member", "commercial", "read_orders") and not can("member", "commercial", "export_orders")


def test_members_never_manage_anything():
    for profile in ("acheteur", "commercial", "lecture"):
        for a in ("manage_data", "manage_team", "manage_keys", "manage_plan", "manage_roles", "read_jobs"):
            assert not can("member", profile, a)
    assert can("member", "lecture", "read_orders") and can("member", "lecture", "read_segments")
