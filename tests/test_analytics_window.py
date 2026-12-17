"""Analytics window boundary: an event exactly at the window end belongs to the last bucket."""

from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from helpers import auth, build_hub
from hub import telemetry


def test_bucket_slot_includes_exact_window_end():
    end = datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
    start = end - timedelta(hours=5)
    # 5 buckets of 1h: [start, start+1h, ..., start+4h], the end instant must be the last
    # bucket, not index 5 (which used to drop an event stamped exactly at `end`).
    assert telemetry._bucket_slot(start, start, 5, 3600) == 0
    assert telemetry._bucket_slot(end - timedelta(seconds=1), start, 5, 3600) == 4
    assert telemetry._bucket_slot(end, start, 5, 3600) == 4
    assert telemetry._bucket_slot(start - timedelta(microseconds=1), start, 5, 3600) is None


def test_event_window_parses_timestamps_not_strings():
    end = datetime(2026, 1, 1, 12, 0, 0, 500000, tzinfo=timezone.utc)
    start = end - timedelta(hours=5)
    assert telemetry._event_in_window(start.isoformat(), start, end) == start
    assert telemetry._event_in_window(end.isoformat(), start, end) == end
    # A timestamp without microseconds in the same second must still parse (string
    # comparison used to put "...:00+00:00" before "...:00.500000+00:00").
    assert telemetry._event_in_window(
        end.replace(microsecond=0).isoformat(), start, end
    ) == end.replace(microsecond=0)
    assert telemetry._event_in_window(
        (start - timedelta(microseconds=1)).isoformat(), start, end
    ) is None
    assert telemetry._event_in_window("not-a-date", start, end) is None
    assert telemetry._event_in_window(None, start, end) is None


class _FixedDateTime(datetime):
    fixed = None

    @classmethod
    def now(cls, tz=None):
        value = cls.fixed
        return value if tz is None else value.astimezone(tz)


def test_analytics_counts_image_stamped_exactly_at_window_end(tmp_path, monkeypatch):
    module, ctx = build_hub(
        monkeypatch, tmp_path, runtime_installed=None, vendor=tmp_path / "no-vendor"
    )
    with TestClient(module.app) as client:
        headers = auth(client)
        account = client.post(
            "/api/accounts",
            headers=headers,
            json={"name": "Boundary", "autostart": False},
        ).json()
        fixed = datetime(2026, 1, 1, 12, 0, 0, 500000, tzinfo=timezone.utc)
        _FixedDateTime.fixed = fixed
        monkeypatch.setattr(telemetry, "datetime", _FixedDateTime)

        job_id = "11111111-1111-4111-8111-111111111111"
        image_id = "22222222-2222-4222-8222-222222222222"
        with ctx.engine.begin() as conn:
            conn.execute(
                ctx.jobs.insert().values(
                    id=job_id,
                    account_id=account["id"],
                    prompt="boundary",
                    aspect_ratio="1:1",
                    quality_preference="best",
                    n=1,
                    status="completed",
                    created_at=fixed.isoformat(),
                    started_at=fixed.isoformat(),
                    finished_at=fixed.isoformat(),
                )
            )
            conn.execute(
                ctx.job_images.insert().values(
                    id=image_id,
                    job_id=job_id,
                    position=0,
                    image_file="boundary.png",
                    stored_at=fixed.isoformat(),
                )
            )
        data = ctx.analytics(5)
        assert data["images"] == 1 and data["jobs"] == 1
        assert sum(x["images"] for x in data["series"]) == 1
        assert data["series"][-1]["completed_jobs"] == 1
    ctx.engine.dispose()
