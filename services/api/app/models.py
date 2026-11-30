"""Relational model (PRD section 13). Geometry is stored as GeoJSON coordinate arrays; on
PostgreSQL the nearby queries run through PostGIS functions (see routes_api.nearby)."""
import uuid
from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def now() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    display_name: Mapped[str] = mapped_column(String)
    role: Mapped[str] = mapped_column(String, default="traveller")  # traveller|contributor|verifier|admin
    preferred_language: Mapped[str] = mapped_column(String, default="hi")
    preferred_travel_mode: Mapped[str] = mapped_column(String, default="walking")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Landmark(Base):
    __tablename__ = "landmarks"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    canonical_name: Mapped[str] = mapped_column(String)
    landmark_type: Mapped[str] = mapped_column(String)  # temple|shop|chowk|market|bus_stand|...
    lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    lng: Mapped[float | None] = mapped_column(Float, nullable=True)
    node_id: Mapped[str | None] = mapped_column(String, nullable=True)
    locality: Mapped[str] = mapped_column(String, default="")
    verification_status: Mapped[str] = mapped_column(String, default="verified")
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=True)


class LandmarkAlias(Base):
    __tablename__ = "landmark_aliases"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    landmark_id: Mapped[str] = mapped_column(ForeignKey("landmarks.id"))
    alias_name: Mapped[str] = mapped_column(String)
    language: Mapped[str] = mapped_column(String, default="en")
    normalized_name: Mapped[str] = mapped_column(String, index=True)


class Node(Base):
    __tablename__ = "geographical_nodes"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    lat: Mapped[float] = mapped_column(Float)
    lng: Mapped[float] = mapped_column(Float)
    source_type: Mapped[str] = mapped_column(String, default="base")
    landmark_id: Mapped[str | None] = mapped_column(String, nullable=True)
    verification_status: Mapped[str] = mapped_column(String, default="verified")
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=True)


class Segment(Base):
    """A directed-or-bidirectional road segment. Only status='active' segments are routable."""

    __tablename__ = "road_segments"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    source_node_id: Mapped[str] = mapped_column(ForeignKey("geographical_nodes.id"))
    target_node_id: Mapped[str] = mapped_column(ForeignKey("geographical_nodes.id"))
    name: Mapped[str] = mapped_column(String, default="")
    geometry: Mapped[list] = mapped_column(JSON)
    distance_m: Mapped[float] = mapped_column(Float)
    source_type: Mapped[str] = mapped_column(String, default="base")  # base|community
    public_access: Mapped[str] = mapped_column(String, default="public")  # public|private|restricted
    verified_modes: Mapped[list] = mapped_column(JSON, default=list)
    reported_modes: Mapped[dict] = mapped_column(JSON, default=dict)
    disputed_modes: Mapped[list] = mapped_column(JSON, default=list)
    one_way: Mapped[bool] = mapped_column(Boolean, default=False)
    surface: Mapped[str] = mapped_column(String, default="unknown")
    closure_status: Mapped[str] = mapped_column(String, default="open")
    status: Mapped[str] = mapped_column(String, default="active")  # candidate|active|suspended|disputed|rejected
    route_id: Mapped[str | None] = mapped_column(String, nullable=True)
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=True)


class VoiceContribution(Base):
    __tablename__ = "voice_contributions"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    contributor_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    kind: Mapped[str] = mapped_column(String, default="route")  # route|transport
    transcription: Mapped[str] = mapped_column(Text)  # raw provider/typed text, never rewritten
    normalized_transcription: Mapped[str] = mapped_column(Text, default="")
    detected_languages: Mapped[list] = mapped_column(JSON, default=list)
    source_language: Mapped[str] = mapped_column(String, default="hi")
    speech_provider: Mapped[str] = mapped_column(String, default="typed_text")
    permitted_audio_reference: Mapped[str | None] = mapped_column(String, nullable=True)
    consent: Mapped[dict] = mapped_column(JSON, default=dict)
    extraction: Mapped[dict] = mapped_column(JSON, default=dict)
    extractor: Mapped[str] = mapped_column(String, default="rule_based")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class CommunityRoute(Base):
    __tablename__ = "community_routes"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    contributor_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    contribution_id: Mapped[str] = mapped_column(ForeignKey("voice_contributions.id"))
    title: Mapped[str] = mapped_column(String)
    description: Mapped[str] = mapped_column(Text, default="")
    origin_name: Mapped[str] = mapped_column(String, default="")
    destination_name: Mapped[str] = mapped_column(String, default="")
    origin_node_id: Mapped[str | None] = mapped_column(String, nullable=True)
    destination_node_id: Mapped[str | None] = mapped_column(String, nullable=True)
    geometry: Mapped[list | None] = mapped_column(JSON, nullable=True)  # null until evidence supports it
    status: Mapped[str] = mapped_column(String, default="draft")
    version: Mapped[int] = mapped_column(Integer, default=1)
    contributor_confirmed: Mapped[bool] = mapped_column(Boolean, default=False)
    reported_access: Mapped[dict] = mapped_column(JSON, default=dict)
    verified_modes: Mapped[list] = mapped_column(JSON, default=list)
    disputed_modes: Mapped[list] = mapped_column(JSON, default=list)
    checks: Mapped[dict] = mapped_column(JSON, default=dict)
    source_language: Mapped[str] = mapped_column(String, default="hi")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False)


class RouteCheckpoint(Base):
    __tablename__ = "route_checkpoints"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    route_id: Mapped[str] = mapped_column(ForeignKey("community_routes.id"))
    sequence_number: Mapped[int] = mapped_column(Integer)
    landmark_id: Mapped[str | None] = mapped_column(String, nullable=True)
    name: Mapped[str] = mapped_column(String)
    lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    lng: Mapped[float | None] = mapped_column(Float, nullable=True)
    maneuver_type: Mapped[str] = mapped_column(String)
    geographical_confidence: Mapped[str] = mapped_column(String, default="unresolved")


class GpsEvidence(Base):
    __tablename__ = "gps_evidence"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    route_id: Mapped[str] = mapped_column(ForeignKey("community_routes.id"))
    submitted_by: Mapped[str] = mapped_column(String)
    consent_status: Mapped[bool] = mapped_column(Boolean, default=False)
    evidence_source: Mapped[str] = mapped_column(String)  # device_gps|simulated_fixture
    trace: Mapped[list] = mapped_column(JSON)
    quality: Mapped[dict] = mapped_column(JSON, default=dict)
    accepted: Mapped[bool] = mapped_column(Boolean, default=False)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Confirmation(Base):
    __tablename__ = "community_confirmations"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    route_id: Mapped[str | None] = mapped_column(String, nullable=True)
    service_id: Mapped[str | None] = mapped_column(String, nullable=True)
    contributor_id: Mapped[str] = mapped_column(String)
    evidence_type: Mapped[str] = mapped_column(String, default="on_site_visit")
    geometry_confirmation: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    accessibility_confirmation: Mapped[dict] = mapped_column(JSON, default=dict)
    public_access_confirmation: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    reported_fare: Mapped[float | None] = mapped_column(Float, nullable=True)
    reported_condition: Mapped[str] = mapped_column(String, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class RouteReport(Base):
    __tablename__ = "route_reports"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    route_id: Mapped[str | None] = mapped_column(String, nullable=True)
    segment_id: Mapped[str | None] = mapped_column(String, nullable=True)
    reporter_id: Mapped[str] = mapped_column(String)
    report_type: Mapped[str] = mapped_column(String)
    description: Mapped[str] = mapped_column(Text, default="")
    moderation_status: Mapped[str] = mapped_column(String, default="open")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class AuditLog(Base):
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    entity: Mapped[str] = mapped_column(String)
    entity_id: Mapped[str] = mapped_column(String)
    action: Mapped[str] = mapped_column(String)
    actor: Mapped[str] = mapped_column(String)
    detail: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class RoutePlan(Base):
    """A computed search result, kept so navigation can start from the exact plan shown."""

    __tablename__ = "route_plans"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    user_id: Mapped[str] = mapped_column(String)
    request: Mapped[dict] = mapped_column(JSON)
    result: Mapped[dict] = mapped_column(JSON)
    graph_version: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class NavigationSession(Base):
    __tablename__ = "navigation_sessions"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    user_id: Mapped[str] = mapped_column(String)
    plan_id: Mapped[str] = mapped_column(String)
    option: Mapped[str] = mapped_column(String)
    travel_mode: Mapped[str] = mapped_column(String)
    route: Mapped[dict] = mapped_column(JSON)
    state: Mapped[dict] = mapped_column(JSON, default=dict)
    session_status: Mapped[str] = mapped_column(String, default="active")
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class TransportService(Base):
    __tablename__ = "transport_services"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    contributor_id: Mapped[str] = mapped_column(String)
    contribution_id: Mapped[str | None] = mapped_column(String, nullable=True)
    transportation_type: Mapped[str] = mapped_column(String)  # shared_auto|e_rickshaw|tempo|local_bus
    name: Mapped[str] = mapped_column(String)
    stops: Mapped[list] = mapped_column(JSON, default=list)  # [{seq, name, landmark_id, node_id}]
    reported_fares: Mapped[list] = mapped_column(JSON, default=list)  # [{amount, source, at}]
    operating_window: Mapped[str | None] = mapped_column(String, nullable=True)
    reported_wait_minutes: Mapped[float | None] = mapped_column(Float, nullable=True)
    verification_status: Mapped[str] = mapped_column(String, default="pending_community_verification")
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    unresolved: Mapped[list] = mapped_column(JSON, default=list)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
