from sqlalchemy import JSON, Boolean, Float, ForeignKey, Integer, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class FindingRecord(Base):
    __tablename__ = "findings"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    review_id: Mapped[str] = mapped_column(ForeignKey("reviews.id", ondelete="CASCADE"), index=True)
    file_path: Mapped[str] = mapped_column(String(512))
    line_number: Mapped[int] = mapped_column(Integer)
    severity: Mapped[str] = mapped_column(String(20), index=True)
    category: Mapped[str] = mapped_column(String(20), index=True)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)
    suggested_fix: Mapped[str] = mapped_column(Text)
    confidence: Mapped[float] = mapped_column(Float)
    source: Mapped[str] = mapped_column(String(30))
    is_deletion_related: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false"
    )
    hypothesis: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    verification_label: Mapped[str] = mapped_column(
        String(30), default="unverified", server_default="unverified"
    )
    structural_validated: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false"
    )
    observation_ids: Mapped[list] = mapped_column(JSON, default=list, server_default=text("'[]'"))
    review: Mapped["ReviewRecord"] = relationship(back_populates="findings")  # noqa: F821
