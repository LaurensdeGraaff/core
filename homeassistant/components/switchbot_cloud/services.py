"""Support for SwitchBot Cloud services."""

from enum import StrEnum
from logging import getLogger
from typing import Any

import probatio
from switchbot_api import ArtFrameCommands
from switchbot_api.vacuum import VacuumCleanMode

from homeassistant.components.vacuum import DOMAIN as VACUUM_DOMAIN
from homeassistant.const import CommonServiceArgument
from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv, service
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.typing import VolDictType

from .const import DOMAIN

_LOGGER = getLogger(__name__)


class SwitchBotCloudService(StrEnum):
    """Store keys for SwitchBot Cloud services."""

    UPLOAD_ART_FRAME_IMAGE = "upload_art_frame_image"
    START_VACUUM_CLEANING = "start_vacuum_cleaning"
    SET_VACUUM_CLEANING_PARAMETERS = "set_vacuum_cleaning_parameters"
    SET_VACUUM_VOLUME = "set_vacuum_volume"


class SwitchBotCloudServiceArgument(StrEnum):
    """Store keys for SwitchBot Cloud service arguments."""

    IMAGE_URL = "image_url"
    MODE = "mode"
    FAN_LEVEL = "fan_level"
    WATER_LEVEL = "water_level"
    CYCLES = "cycles"
    VOLUME = "volume"


UPLOAD_IMAGE_SCHEMA = probatio.Schema(
    {
        probatio.Required(CommonServiceArgument.DEVICE_ID): probatio.All(
            probatio.EnsureList(), [cv.string], probatio.NonEmpty()
        ),
        probatio.Required(SwitchBotCloudServiceArgument.IMAGE_URL): cv.url,
    }
)


def _integer(value: Any) -> int:
    """Validate an integer without coercing booleans or fractional values."""
    if type(value) is not int:
        raise probatio.Invalid("expected an integer")
    return value


FAN_LEVEL_SCHEMA = probatio.All(_integer, probatio.Range(min=1, max=4))
WATER_LEVEL_SCHEMA = probatio.All(_integer, probatio.Range(min=1, max=2))
CYCLES_SCHEMA = probatio.All(_integer, probatio.Range(min=1, max=2639999))
VOLUME_SCHEMA = probatio.All(_integer, probatio.Range(min=0, max=100))

START_VACUUM_CLEANING_SCHEMA: VolDictType = {
    probatio.Optional(SwitchBotCloudServiceArgument.MODE, default="sweep"): probatio.In(
        (VacuumCleanMode.SWEEP.value, VacuumCleanMode.MOP.value)
    ),
    probatio.Optional(
        SwitchBotCloudServiceArgument.FAN_LEVEL, default=1
    ): FAN_LEVEL_SCHEMA,
    probatio.Optional(SwitchBotCloudServiceArgument.CYCLES, default=1): CYCLES_SCHEMA,
}
SET_VACUUM_CLEANING_PARAMETERS_SCHEMA: VolDictType = {
    probatio.Optional(SwitchBotCloudServiceArgument.FAN_LEVEL): FAN_LEVEL_SCHEMA,
    probatio.Optional(SwitchBotCloudServiceArgument.WATER_LEVEL): WATER_LEVEL_SCHEMA,
    probatio.Optional(SwitchBotCloudServiceArgument.CYCLES): CYCLES_SCHEMA,
}
SET_VACUUM_VOLUME_SCHEMA: VolDictType = {
    probatio.Required(SwitchBotCloudServiceArgument.VOLUME): VOLUME_SCHEMA,
}


async def handle_upload_image(call: ServiceCall) -> None:
    """Handle Ai Art Frame Upload Image."""
    hass = call.hass
    image_url = call.data[SwitchBotCloudServiceArgument.IMAGE_URL]
    device_ids = call.data.get(CommonServiceArgument.DEVICE_ID, [])

    for ha_device_id in device_ids:
        device, config_entry = service.async_get_device_and_config_entry(
            hass, DOMAIN, ha_device_id
        )

        device_mac = next(
            (iid[1] for iid in device.identifiers if iid[0] == DOMAIN), None
        )
        if device_mac is None:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="no_valid_mac_address",
            )

        await config_entry.runtime_data.api.send_command(
            device_id=device_mac,
            command=ArtFrameCommands.UPLOAD.value,
            command_type="command",
            parameters={"imageUrl": image_url},
        )


async def async_handle_vacuum_action(entity: Entity, call: ServiceCall) -> None:
    """Run a K11+ Pro action."""
    from .vacuum import SwitchBotCloudVacuumK11PlusPro  # noqa: PLC0415

    if not isinstance(entity, SwitchBotCloudVacuumK11PlusPro):
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="unsupported_vacuum_model",
        )

    data = call.data
    match call.service:
        case SwitchBotCloudService.START_VACUUM_CLEANING:
            await entity.async_start_cleaning(
                VacuumCleanMode(data[SwitchBotCloudServiceArgument.MODE]),
                data[SwitchBotCloudServiceArgument.FAN_LEVEL],
                data[SwitchBotCloudServiceArgument.CYCLES],
            )
        case SwitchBotCloudService.SET_VACUUM_CLEANING_PARAMETERS:
            fan_level = data.get(SwitchBotCloudServiceArgument.FAN_LEVEL)
            water_level = data.get(SwitchBotCloudServiceArgument.WATER_LEVEL)
            cycles = data.get(SwitchBotCloudServiceArgument.CYCLES)
            if fan_level is None and water_level is None and cycles is None:
                raise ServiceValidationError(
                    translation_domain=DOMAIN,
                    translation_key="missing_vacuum_cleaning_parameter",
                )
            await entity.async_set_cleaning_parameters(
                fan_level=fan_level, water_level=water_level, cycles=cycles
            )
        case SwitchBotCloudService.SET_VACUUM_VOLUME:
            await entity.async_set_volume(data[SwitchBotCloudServiceArgument.VOLUME])


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register the SwitchBot Cloud services."""
    hass.services.async_register(
        DOMAIN,
        SwitchBotCloudService.UPLOAD_ART_FRAME_IMAGE,
        handle_upload_image,
        schema=UPLOAD_IMAGE_SCHEMA,
    )
    for name, schema in (
        (SwitchBotCloudService.START_VACUUM_CLEANING, START_VACUUM_CLEANING_SCHEMA),
        (
            SwitchBotCloudService.SET_VACUUM_CLEANING_PARAMETERS,
            SET_VACUUM_CLEANING_PARAMETERS_SCHEMA,
        ),
        (SwitchBotCloudService.SET_VACUUM_VOLUME, SET_VACUUM_VOLUME_SCHEMA),
    ):
        service.async_register_platform_entity_service(
            hass,
            DOMAIN,
            name,
            entity_domain=VACUUM_DOMAIN,
            schema=schema,
            func=async_handle_vacuum_action,
        )
