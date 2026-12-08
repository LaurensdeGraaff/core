"""Tests for SwitchBot Cloud K11+ Pro vacuum actions."""

from collections.abc import Generator
from unittest.mock import AsyncMock, patch

import probatio
import pytest
from switchbot_api import Device, SwitchBotAPI
from switchbot_api.vacuum import RobotVacuumK11ProCommands

from homeassistant.components.switchbot_cloud.const import DOMAIN
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import TargetKey
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError

from . import configure_integration

K11_PLUS_PRO_DEVICE_ID = "AABBCCDDEEFF"
K11_PLUS_PRO_ENTITY_ID = "vacuum.k11_plus_pro"
K11_PLUS_ENTITY_ID = "vacuum.k11_plus"
START_CLEANING = "start_vacuum_cleaning"
SET_CLEANING_PARAMETERS = "set_vacuum_cleaning_parameters"
SET_VOLUME = "set_vacuum_volume"


@pytest.fixture
async def setup_vacuums(
    hass: HomeAssistant, mock_list_devices: AsyncMock, mock_get_status: AsyncMock
) -> None:
    """Set up a K11+ Pro and a K11+ using mocked SwitchBot Cloud devices."""
    devices = [
        Device(
            deviceId=K11_PLUS_PRO_DEVICE_ID,
            deviceName="K11 Plus Pro",
            deviceType="Robot Vacuum Cleaner K11 Plus Pro",
            hubDeviceId=None,
        ),
        Device(
            deviceId="AABBCCDDEE00",
            deviceName="K11 Plus",
            deviceType="Robot Vacuum Cleaner K11 Plus",
            hubDeviceId=None,
        ),
    ]
    mock_list_devices.return_value = devices
    statuses = {
        device.device_id: {
            "deviceId": device.device_id,
            "deviceType": device.device_type,
            "battery": 88,
            "workingStatus": "ChargeDone",
            "onlineStatus": "online",
        }
        for device in devices
    }
    mock_get_status.side_effect = statuses.__getitem__

    entry = await configure_integration(hass)
    assert entry.state is ConfigEntryState.LOADED
    assert hass.states.get(K11_PLUS_PRO_ENTITY_ID) is not None
    assert hass.states.get(K11_PLUS_ENTITY_ID) is not None


@pytest.fixture
def mock_send_command() -> Generator[AsyncMock]:
    """Mock sending commands to SwitchBot Cloud."""
    with patch.object(SwitchBotAPI, "send_command") as send_command:
        yield send_command


pytestmark = pytest.mark.usefixtures("setup_vacuums")


@pytest.mark.parametrize(
    ("service", "service_data", "command", "parameters"),
    [
        pytest.param(
            START_CLEANING,
            {"mode": "mop", "fan_level": 2, "cycles": 2},
            RobotVacuumK11ProCommands.START_CLEAN,
            {"action": "mop", "param": {"fanLevel": 2, "times": 2}},
            id="start-mop",
        ),
        pytest.param(
            START_CLEANING,
            {},
            RobotVacuumK11ProCommands.START_CLEAN,
            {"action": "sweep", "param": {"fanLevel": 1, "times": 1}},
            id="start-defaults",
        ),
        pytest.param(
            SET_CLEANING_PARAMETERS,
            {"fan_level": 4},
            RobotVacuumK11ProCommands.CHANGE_PARAMETERS,
            {"fanLevel": 4},
            id="fan-only",
        ),
        pytest.param(
            SET_CLEANING_PARAMETERS,
            {"water_level": 2},
            RobotVacuumK11ProCommands.CHANGE_PARAMETERS,
            {"waterLevel": 2},
            id="water-only",
        ),
        pytest.param(
            SET_CLEANING_PARAMETERS,
            {"cycles": 2_639_999},
            RobotVacuumK11ProCommands.CHANGE_PARAMETERS,
            {"times": 2_639_999},
            id="cycles-only",
        ),
        pytest.param(
            SET_CLEANING_PARAMETERS,
            {"fan_level": 3, "water_level": 1, "cycles": 2},
            RobotVacuumK11ProCommands.CHANGE_PARAMETERS,
            {"fanLevel": 3, "waterLevel": 1, "times": 2},
            id="all-cleaning-parameters",
        ),
        pytest.param(
            SET_VOLUME,
            {"volume": 40},
            RobotVacuumK11ProCommands.SET_VOLUME,
            "40",
            id="volume",
        ),
        pytest.param(
            SET_VOLUME,
            {"volume": 0},
            RobotVacuumK11ProCommands.SET_VOLUME,
            "0",
            id="minimum-volume",
        ),
        pytest.param(
            SET_VOLUME,
            {"volume": 100},
            RobotVacuumK11ProCommands.SET_VOLUME,
            "100",
            id="maximum-volume",
        ),
    ],
)
async def test_k11_plus_pro_action_payload(
    hass: HomeAssistant,
    mock_send_command: AsyncMock,
    service: str,
    service_data: dict[str, int | str],
    command: RobotVacuumK11ProCommands,
    parameters: dict[str, int | str | dict[str, int]] | str,
) -> None:
    """Send only the parameters for the selected action to the K11+ Pro."""
    await hass.services.async_call(
        DOMAIN,
        service,
        service_data.copy(),
        target={TargetKey.ENTITY_ID: K11_PLUS_PRO_ENTITY_ID},
        blocking=True,
    )

    mock_send_command.assert_awaited_once_with(
        K11_PLUS_PRO_DEVICE_ID, command, "command", parameters
    )


@pytest.mark.parametrize(
    ("service", "service_data"),
    [
        pytest.param(START_CLEANING, {"mode": "sweep_mop"}, id="unsupported-mode"),
        pytest.param(START_CLEANING, {"fan_level": 0}, id="start-fan-below-range"),
        pytest.param(START_CLEANING, {"fan_level": 5}, id="start-fan-above-range"),
        pytest.param(START_CLEANING, {"cycles": 0}, id="start-cycles-below-range"),
        pytest.param(
            START_CLEANING, {"cycles": 2_640_000}, id="start-cycles-above-range"
        ),
        pytest.param(SET_CLEANING_PARAMETERS, {}, id="empty-cleaning-parameters"),
        pytest.param(
            SET_CLEANING_PARAMETERS, {"fan_level": 0}, id="set-fan-below-range"
        ),
        pytest.param(
            SET_CLEANING_PARAMETERS, {"fan_level": 5}, id="set-fan-above-range"
        ),
        pytest.param(
            SET_CLEANING_PARAMETERS, {"water_level": 0}, id="water-below-range"
        ),
        pytest.param(
            SET_CLEANING_PARAMETERS, {"water_level": 3}, id="water-above-range"
        ),
        pytest.param(
            SET_CLEANING_PARAMETERS, {"cycles": 0}, id="set-cycles-below-range"
        ),
        pytest.param(
            SET_CLEANING_PARAMETERS, {"cycles": 2_640_000}, id="set-cycles-above-range"
        ),
        pytest.param(SET_VOLUME, {}, id="missing-volume"),
        pytest.param(SET_VOLUME, {"volume": -1}, id="volume-below-range"),
        pytest.param(SET_VOLUME, {"volume": 101}, id="volume-above-range"),
        pytest.param(SET_VOLUME, {"volume": 40.5}, id="non-integer-volume"),
    ],
)
async def test_k11_plus_pro_action_rejects_invalid_data(
    hass: HomeAssistant,
    mock_send_command: AsyncMock,
    service: str,
    service_data: dict[str, int | float | str],
) -> None:
    """Reject invalid action parameters before sending a command."""
    with pytest.raises((probatio.Invalid, ServiceValidationError)):
        await hass.services.async_call(
            DOMAIN,
            service,
            service_data.copy(),
            target={TargetKey.ENTITY_ID: K11_PLUS_PRO_ENTITY_ID},
            blocking=True,
        )

    mock_send_command.assert_not_called()


@pytest.mark.parametrize(
    ("service", "service_data"),
    [
        pytest.param(START_CLEANING, {}, id="start-cleaning"),
        pytest.param(
            SET_CLEANING_PARAMETERS, {"fan_level": 2}, id="cleaning-parameters"
        ),
        pytest.param(SET_VOLUME, {"volume": 40}, id="volume"),
    ],
)
async def test_k11_plus_pro_action_rejects_other_vacuum(
    hass: HomeAssistant,
    mock_send_command: AsyncMock,
    service: str,
    service_data: dict[str, int],
) -> None:
    """Reject the K11+ even though it uses the same vacuum command set."""
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN,
            service,
            service_data.copy(),
            target={TargetKey.ENTITY_ID: K11_PLUS_ENTITY_ID},
            blocking=True,
        )

    mock_send_command.assert_not_called()
