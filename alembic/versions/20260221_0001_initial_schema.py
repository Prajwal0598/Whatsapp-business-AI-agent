"""initial schema

Revision ID: 20260221_0001
Revises: 
Create Date: 2026-02-21 00:00:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "20260221_0001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


conversation_state_enum = sa.Enum(
    "START",
    "ASK_NAME",
    "ASK_REASON",
    "ASK_PREFERRED_DATE",
    "COMPLETE",
    name="conversation_state",
)

message_direction_enum = sa.Enum("incoming", "outgoing", name="message_direction")
message_status_enum = sa.Enum("received", "sent", "delivered", "read", "failed", name="message_status")
appointment_status_enum = sa.Enum(
    "pending",
    "contacted",
    "confirmed",
    "cancelled",
    name="appointment_status",
)


def upgrade() -> None:
    bind = op.get_bind()
    conversation_state_enum.create(bind, checkfirst=True)
    message_direction_enum.create(bind, checkfirst=True)
    message_status_enum.create(bind, checkfirst=True)
    appointment_status_enum.create(bind, checkfirst=True)

    op.create_table(
        "clinics",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("whatsapp_phone_number_id", sa.String(length=64), nullable=False),
        sa.Column("whatsapp_business_account_id", sa.String(length=64), nullable=True),
        sa.Column("timezone", sa.String(length=64), nullable=False),
        sa.Column("source", sa.String(length=32), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("whatsapp_phone_number_id"),
    )
    op.create_index("ix_clinics_whatsapp_phone_number_id", "clinics", ["whatsapp_phone_number_id"], unique=True)

    op.create_table(
        "patients",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("clinic_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("whatsapp_user_id", sa.String(length=32), nullable=False),
        sa.Column("full_name", sa.String(length=255), nullable=True),
        sa.Column("phone_number", sa.String(length=32), nullable=True),
        sa.Column("reason_for_visit", sa.Text(), nullable=True),
        sa.Column("preferred_appointment_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("preferred_appointment_text", sa.String(length=128), nullable=True),
        sa.Column("conversation_state", conversation_state_enum, nullable=False),
        sa.Column("source", sa.String(length=32), nullable=False),
        sa.Column("crm_synced_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("lead_completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["clinic_id"], ["clinics.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("clinic_id", "whatsapp_user_id", name="uq_patients_clinic_whatsapp_user"),
    )
    op.create_index("ix_patients_clinic_id", "patients", ["clinic_id"], unique=False)
    op.create_index("ix_patients_whatsapp_user_id", "patients", ["whatsapp_user_id"], unique=False)
    op.create_index("ix_patients_clinic_phone", "patients", ["clinic_id", "phone_number"], unique=False)
    op.create_index("ix_patients_clinic_created", "patients", ["clinic_id", "first_seen_at"], unique=False)

    op.create_table(
        "messages",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("clinic_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("patient_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("direction", message_direction_enum, nullable=False),
        sa.Column("message_type", sa.String(length=32), nullable=False),
        sa.Column("content", sa.Text(), nullable=True),
        sa.Column("meta_message_id", sa.String(length=128), nullable=True),
        sa.Column("whatsapp_message_id", sa.String(length=128), nullable=True),
        sa.Column("in_reply_to_message_id", sa.String(length=128), nullable=True),
        sa.Column("status", message_status_enum, nullable=False),
        sa.Column("source", sa.String(length=32), nullable=False),
        sa.Column("raw_payload", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["clinic_id"], ["clinics.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["patient_id"], ["patients.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("meta_message_id"),
        sa.UniqueConstraint("whatsapp_message_id"),
    )
    op.create_index("ix_messages_clinic_id", "messages", ["clinic_id"], unique=False)
    op.create_index("ix_messages_patient_id", "messages", ["patient_id"], unique=False)
    op.create_index("ix_messages_meta_message_id", "messages", ["meta_message_id"], unique=True)
    op.create_index("ix_messages_whatsapp_message_id", "messages", ["whatsapp_message_id"], unique=True)
    op.create_index("ix_messages_clinic_created", "messages", ["clinic_id", "created_at"], unique=False)
    op.create_index(
        "ix_messages_clinic_patient_created",
        "messages",
        ["clinic_id", "patient_id", "created_at"],
        unique=False,
    )

    op.create_table(
        "appointment_requests",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("clinic_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("patient_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("reason_for_visit", sa.Text(), nullable=True),
        sa.Column("preferred_appointment_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("preferred_appointment_text", sa.String(length=128), nullable=True),
        sa.Column("status", appointment_status_enum, nullable=False),
        sa.Column("source", sa.String(length=32), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["clinic_id"], ["clinics.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["patient_id"], ["patients.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_appointment_requests_clinic_id", "appointment_requests", ["clinic_id"], unique=False)
    op.create_index("ix_appointments_clinic_status_created", "appointment_requests", ["clinic_id", "status", "created_at"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_appointments_clinic_status_created", table_name="appointment_requests")
    op.drop_index("ix_appointment_requests_clinic_id", table_name="appointment_requests")
    op.drop_table("appointment_requests")

    op.drop_index("ix_messages_clinic_patient_created", table_name="messages")
    op.drop_index("ix_messages_clinic_created", table_name="messages")
    op.drop_index("ix_messages_whatsapp_message_id", table_name="messages")
    op.drop_index("ix_messages_meta_message_id", table_name="messages")
    op.drop_index("ix_messages_patient_id", table_name="messages")
    op.drop_index("ix_messages_clinic_id", table_name="messages")
    op.drop_table("messages")

    op.drop_index("ix_patients_clinic_created", table_name="patients")
    op.drop_index("ix_patients_clinic_phone", table_name="patients")
    op.drop_index("ix_patients_whatsapp_user_id", table_name="patients")
    op.drop_index("ix_patients_clinic_id", table_name="patients")
    op.drop_table("patients")

    op.drop_index("ix_clinics_whatsapp_phone_number_id", table_name="clinics")
    op.drop_table("clinics")

    bind = op.get_bind()
    appointment_status_enum.drop(bind, checkfirst=True)
    message_status_enum.drop(bind, checkfirst=True)
    message_direction_enum.drop(bind, checkfirst=True)
    conversation_state_enum.drop(bind, checkfirst=True)
