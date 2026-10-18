from __future__ import annotations

import json

from sqlalchemy import Integer, String, Text, delete
from sqlalchemy.orm import Mapped, mapped_column

from ...contracts.errors import DomainRejection, ErrorCode
from ...contracts.printing import ShopSettings
from ...kernel.buses import HandlerResult
from ...kernel.db import Base
from ...kernel.event_store import NewEvent


class PrintSettingsRow(Base):
    __tablename__ = "prn_settings"
    settings_id: Mapped[str] = mapped_column(String, primary_key=True)
    version: Mapped[int] = mapped_column(Integer)
    settings_json: Mapped[str] = mapped_column(Text)


def read_settings(session):
    row = session.get(PrintSettingsRow, "main")
    return json.loads(row.settings_json) if row else ShopSettings().model_dump()


class GetSettingsQuery:
    name = "printing.getSettings"

    def read(self, params, session):
        return read_settings(session)


class SaveSettingsHandler:
    name = "printing.saveSettings"
    context = "printing"

    def handle(self, payload, context):
        try:
            settings = ShopSettings.model_validate(payload)
        except ValueError as error:
            raise DomainRejection(ErrorCode.VALIDATION_FAILED, "print settings", str(error)) from error
        if not settings.pharmacy.name.strip():
            raise DomainRejection(ErrorCode.VALIDATION_FAILED, "pharmacy", "Enter the pharmacy name.")
        current = read_settings(context.session)
        if settings.version != current["version"]:
            raise DomainRejection(ErrorCode.VALIDATION_FAILED, "settings version", "Settings changed on another screen. Reload before saving.")
        settings.version += 1
        settings.printing.configured = True
        saved = settings.model_dump()
        return HandlerResult(events=[NewEvent("print_settings", "main", "PrintSettingsSaved", saved)], result=saved)


class SettingsProjector:
    name = "prn_settings"
    context = "printing"
    version = 1

    def handles(self, event_type):
        return event_type == "PrintSettingsSaved"

    def apply(self, session, event):
        settings = json.loads(event.payload)
        row = session.get(PrintSettingsRow, "main")
        if row is None:
            row = PrintSettingsRow(settings_id="main", version=0, settings_json="{}")
            session.add(row)
        row.version = settings["version"]
        row.settings_json = json.dumps(settings, ensure_ascii=False)

    def reset(self, session):
        session.execute(delete(PrintSettingsRow))