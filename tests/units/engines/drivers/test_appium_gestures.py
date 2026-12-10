"""Long Press and Drag reach the Appium server as W3C pointer actions: a finger on a phone, the mouse on a desktop."""
import pytest
from appium.webdriver.common.appiumby import AppiumBy
from selenium.common.exceptions import WebDriverException

from optics_framework.common.error import Code, OpticsError
from tests.units.fake_appium import AppiumServer, appium_driver, started_driver

ANDROID = {"platformName": "Android", "appium:automationName": "UiAutomator2", "appium:appPackage": "in.app"}
MAC = {"platformName": "Mac", "appium:automationName": "Xa11y", "appium:app": "com.apple.Notes"}
TIZEN = {"platformName": "TizenTV", "appium:automationName": "TizenTV", "appium:appPackage": "in.app"}
PLATFORMS = [pytest.param(ANDROID, "touch", id="Android"), pytest.param(MAC, "mouse", id="a desktop")]
# Notes reaches below the 2000-high window, so only its part on the screen, 1600-2000, is pressed.
PAGE = '<hierarchy><row text="Groceries" bounds="[0,400][1000,500]"/><row text="Notes" bounds="[0,1600][1000,2400]"/></hierarchy>'
WINDOWS = {"xa11y: listWindows": [{"name": "Notes", "active": True, "bounds": {"x": 0, "y": 0, "width": 1000, "height": 2000}}]}


def gestures(server):
    """Each pointer action sequence the server got: its pointer type and its actions."""
    return [(pointer["parameters"]["pointerType"], pointer["actions"])
            for _, payload in server.commands("actions") for pointer in payload["actions"]]


def move(x, y, ms=0):
    return {"type": "pointerMove", "duration": ms, "x": x, "y": y, "origin": "viewport"}


def pause(ms):
    return {"type": "pause", "duration": ms}


DOWN = {"type": "pointerDown", "duration": 0, "button": 0}
UP = {"type": "pointerUp", "duration": 0, "button": 0}


def row(server, text):
    return server.nodes(AppiumBy.XPATH, f"//*[@text='{text}']")[0]


@pytest.mark.parametrize(("capabilities", "pointer"), PLATFORMS)
def test_a_long_press_holds_the_middle_of_the_part_of_the_element_on_the_screen(monkeypatch, capabilities, pointer):
    server = AppiumServer(WINDOWS, page=PAGE)
    started_driver(monkeypatch, server, capabilities).long_press(row(server, "Notes"), 1.5)
    assert gestures(server) == [(pointer, [move(500, 1800), DOWN, pause(1500), UP])]


@pytest.mark.parametrize(("capabilities", "pointer", "hold"), [
    pytest.param(ANDROID, "touch", 1000, id="Android holds before it moves"),
    pytest.param(MAC, "mouse", 0, id="a desktop moves at once"),
])
def test_a_drag_moves_the_pressed_pointer_from_the_element_to_a_point(monkeypatch, capabilities, pointer, hold):
    server = AppiumServer(WINDOWS, page=PAGE)
    started_driver(monkeypatch, server, capabilities).drag(row(server, "Groceries"), (500, 1800))
    assert gestures(server) == [(pointer, [move(500, 450), DOWN, pause(hold), move(500, 1800, 1000), pause(500), UP])]


def test_a_gesture_the_server_refuses_fails_the_step_and_lets_go_of_the_pointer(monkeypatch):
    server = AppiumServer({"actions": WebDriverException("An unknown server-side error occurred")}, page=PAGE)
    driver, groceries = started_driver(monkeypatch, server, ANDROID), row(server, "Groceries")
    with pytest.raises(OpticsError) as refused:
        driver.long_press(groceries, 1)
    assert refused.value.code == Code.E0401
    assert [command for command, *_ in server.commands("actions", "clearActionState")] == ["actions", "clearActionState"]


@pytest.mark.parametrize("gesture", [
    pytest.param(lambda driver: driver.long_press((10, 10), 1), id="long press"),
    pytest.param(lambda driver: driver.drag((10, 10), (10, 90)), id="drag"),
])
def test_a_tv_has_no_pointer_for_a_gesture(monkeypatch, gesture):
    server = AppiumServer()
    driver = appium_driver(monkeypatch, server, TIZEN)
    with pytest.raises(OpticsError) as refused:
        gesture(driver)
    assert refused.value.code == Code.E0105
    assert (driver.supports("long_press"), driver.supports("drag"), server.commands("actions")) == (False, False, [])


def fingers(server):
    """Each finger of the pinch the server got: where it lands and where it lifts."""
    (_, payload), = server.commands("actions")
    return [(pointer["id"], pointer["parameters"]["pointerType"], [(a["x"], a["y"]) for a in pointer["actions"] if a["type"] == "pointerMove"])
            for pointer in payload["actions"]]


@pytest.mark.parametrize(("scale", "left", "right"), [
    pytest.param(2, [(300, 450), (100, 450)], [(700, 450), (900, 450)], id="spread to zoom in"),
    pytest.param(0.5, [(100, 450), (300, 450)], [(900, 450), (700, 450)], id="pinch to zoom out"),
])
def test_a_pinch_moves_two_fingers_at_once_across_the_element(monkeypatch, scale, left, right):
    server = AppiumServer(WINDOWS, page=PAGE)
    started_driver(monkeypatch, server, ANDROID).pinch(row(server, "Groceries"), scale)
    # Groceries is 1000 wide and 100 high: the fingers move in a row through its middle, (500, 450), the wide gap
    # reaching 4/5 of the way to its edges.
    assert fingers(server) == [("finger", "touch", left), ("finger2", "touch", right)]
    finger = server.commands("actions")[0][1]["actions"][0]["actions"]
    assert [a["type"] for a in finger] == ["pointerMove", "pointerDown", "pause", "pointerMove", "pause", "pointerUp"]


def test_a_pinch_at_a_point_uses_the_screen_around_it_and_the_axis_with_more_room(monkeypatch):
    server = AppiumServer(WINDOWS, page=PAGE)
    driver = started_driver(monkeypatch, server, ANDROID)
    width = driver.app_area()["width"]
    driver.pinch((width // 2, 200), 4)
    # 200 from the top, the point has more room across than up and down.
    wide = round(width // 2 * 0.8)
    assert fingers(server)[1][2] == [(width // 2 + wide // 4, 200), (width // 2 + wide, 200)]


def test_a_pinch_never_lets_the_fingers_meet(monkeypatch):
    server = AppiumServer(WINDOWS, page=PAGE)
    started_driver(monkeypatch, server, ANDROID).pinch(row(server, "Groceries"), 0.01)
    assert fingers(server)[0][2] == [(100, 450), (480, 450)]


def test_a_desktop_and_a_tv_have_no_two_fingers_to_pinch(monkeypatch):
    for capabilities in (MAC, TIZEN):
        server = AppiumServer(WINDOWS)
        driver = appium_driver(monkeypatch, server, capabilities)
        with pytest.raises(OpticsError) as refused:
            driver.pinch((10, 10), 2)
        assert (refused.value.code, driver.supports("pinch"), server.commands("actions")) == (Code.E0105, False, [])
