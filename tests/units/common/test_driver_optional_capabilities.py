import pytest

from optics_framework.common.driver_interface import DriverInterface
from optics_framework.common.error import Code, OpticsError


class _BareDriver(DriverInterface):
    pass


_BareDriver.__abstractmethods__ = frozenset()


@pytest.mark.asyncio
async def test_remote_session_skips_artifacts_and_one_broken_finalizer_preserves_other_paths(tmp_path):
    from types import SimpleNamespace
    from optics_framework.common.session_manager import Session

    class RecordingDriver(_BareDriver):
        def start_run_artifacts(self, output_dir):
            assert output_dir == str(tmp_path)
            return lambda failed: [tmp_path / "trace.zip"] if failed else []

    session = SimpleNamespace(
        config=SimpleNamespace(execution_output_path=str(tmp_path), remote_caller=True),
        driver=SimpleNamespace(instances=[_BareDriver(), RecordingDriver()]),
    )
    callbacks = []
    await Session.start_run_artifacts(session, callbacks)
    assert callbacks == []
    session.config.remote_caller = False
    await Session.start_run_artifacts(session, callbacks)

    def broken(failed):
        raise OSError("could not save")

    assert await Session.finish_run_artifacts([broken, *callbacks], True) == [tmp_path / "trace.zip"]


def test_invalid_trace_setting_names_the_configuration_error():
    from optics_framework.engines.drivers.playwright import Playwright

    with pytest.raises(OpticsError, match="trace_on_failure") as excinfo:
        Playwright({"capabilities": {"trace_on_failure": "yes"}})
    assert excinfo.value.code == Code.E0501


def test_a_driver_without_two_fingers_refuses_a_pinch():
    driver = _BareDriver()
    with pytest.raises(OpticsError) as refused:
        driver.pinch((10, 10), 2)
    assert (refused.value.code, driver.supports("pinch")) == (Code.E0105, False)


@pytest.mark.parametrize(("area", "start", "end"), [
    pytest.param({"x": 0, "y": 0, "width": 400, "height": 100}, ((120, 50), (280, 50)), ((40, 50), (360, 50)), id="across a wide area"),
    pytest.param({"x": 0, "y": 0, "width": 100, "height": 400}, ((50, 120), (50, 280)), ((50, 40), (50, 360)), id="up and down a tall one"),
])
def test_a_pinch_spreads_the_fingers_along_the_axis_with_more_room(area, start, end):
    from optics_framework.common.driver_interface import pinch_fingers

    centre = (area["width"] / 2, area["height"] / 2)
    assert pinch_fingers(centre, area, 2) == (start, end)
    assert pinch_fingers(centre, area, 0.5) == (end, start)


def test_a_pinch_refuses_an_area_with_no_room_for_two_fingers():
    from optics_framework.common.driver_interface import pinch_fingers

    with pytest.raises(OpticsError) as refused:
        pinch_fingers((10, 10), {"x": 0, "y": 0, "width": 20, "height": 20}, 2)
    assert refused.value.code == Code.E0401
