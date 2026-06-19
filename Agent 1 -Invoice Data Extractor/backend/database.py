"""Database module for Invoice Data Extractor.

Connects to the central mock_erp.db (SQLite) for persisting invoice records
and extraction results. Uses the shared `invoices` and `extracted_invoices` tables.
"""

import logging
from datetime import datetime, timezone
from enum import Enum as PyEnum

from sqlalchemy import create_engine, Column, Integer, String, Float, DateTime, Text, ForeignKey, event
from sqlalchemy.orm import declarative_base, sessionmaker, Session, relationship

logger = logging.getLogger(__name__)

Base = declarative_base()


class InvoiceStatus(str, PyEnum):
    RECEIVED = "RECEIVED"
    EXTRACTED = "EXTRACTED"
    VALIDATED = "VALIDATED"
    APPROVED = "APPROVED"
    POSTED = "POSTED"


class InvoiceRecord(Base):
    """SQLAlchemy model mapping to the central `invoices` table in mock_erp.db."""

    __tablename__ = "invoices"

    invoice_id = Column(Integer, primary_key=True, autoincrement=True)
    vendor_id = Column(Integer, nullable=True)
    invoice_number = Column(String, nullable=True)
    invoice_date = Column(String, nullable=True)
    invoice_amount = Column(Float, nullable=True)
    currency = Column(String, default="INR")
    po_number = Column(String, nullable=True)
    status = Column(String, nullable=False, default=InvoiceStatus.RECEIVED.value)
    extraction_status = Column(String, nullable=True)
    approval_status = Column(String, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    # Additional fields used by Agent 1 for file tracking
    # These are not in the central schema but we keep them as transient attributes
    extractions = relationship("ExtractedInvoiceRecord", back_populates="invoice")


class ExtractedInvoiceRecord(Base):
    """SQLAlchemy model mapping to the central `extracted_invoices` table."""

    __tablename__ = "extracted_invoices"

    id = Column(Integer, primary_key=True, autoincrement=True)
    invoice_id = Column(Integer, ForeignKey("invoices.invoice_id"), nullable=False)
    extracted_json = Column(Text, nullable=False)
    overall_confidence = Column(Float, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    invoice = relationship("InvoiceRecord", back_populates="extractions")


class DatabaseManager:
    """Manages database connections, sessions, and CRUD operations against central DB."""

    def __init__(self, database_url: str):
        self.engine = create_engine(
            database_url,
            connect_args={"check_same_thread": False},  # SQLite thread safety
        )
        self.SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=self.engine)

        # Enable foreign key enforcement for SQLite
        @event.listens_for(self.engine, "connect")
        def set_sqlite_pragma(dbapi_connection, connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    def init_db(self) -> None:
        """Verify connection to the central database (tables already exist via init_db.py)."""
        # Tables are managed by Database/init_db.py — just log readiness
        logger.info("Connected to central mock_erp.db — tables managed externally")

    def get_session(self) -> Session:
        """Get a new database session."""
        return self.SessionLocal()

    def get_status_counts(self) -> dict[str, int]:
        """Get aggregated counts of invoices by status."""
        session = self.get_session()
        try:
            total = session.query(InvoiceRecord).count()
            extracted = session.query(InvoiceRecord).filter(InvoiceRecord.status == InvoiceStatus.EXTRACTED.value).count()
            validated = session.query(InvoiceRecord).filter(InvoiceRecord.status == InvoiceStatus.VALIDATED.value).count()
            approved = session.query(InvoiceRecord).filter(InvoiceRecord.status == InvoiceStatus.APPROVED.value).count()
            posted = session.query(InvoiceRecord).filter(InvoiceRecord.status == InvoiceStatus.POSTED.value).count()

            return {
                "total": total,
                "extracted": extracted,
                "validated": validated,
                "approved": approved,
                "posted": posted,
            }
        finally:
            session.close()
