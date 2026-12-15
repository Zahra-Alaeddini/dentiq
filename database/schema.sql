-- =====================================================================
-- Dental AI Platform - Core Database Schema (PostgreSQL 15+)
-- Extensible for future specialist agents (ophthalmology, cardiology, ...)
-- =====================================================================

CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS vector; -- pgvector, for RAG embeddings in MVP

-- ---------------------------------------------------------------------
-- Users & Roles
-- ---------------------------------------------------------------------
CREATE TYPE user_role AS ENUM ('patient', 'clinician', 'clinic_admin', 'platform_admin');
CREATE TYPE preferred_lang AS ENUM ('fa', 'en', 'ar');

CREATE TABLE users (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    email VARCHAR(255) UNIQUE NOT NULL,
    phone VARCHAR(32),
    hashed_password VARCHAR(255) NOT NULL,
    role user_role NOT NULL DEFAULT 'patient',
    preferred_language preferred_lang NOT NULL DEFAULT 'en',
    full_name VARCHAR(255),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Basic clinical profile of a patient (kept minimal & separate from auth)
CREATE TABLE patients (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    birth_year INT,
    gender VARCHAR(16),
    country VARCHAR(64) DEFAULT 'OM',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Explicit, timestamped consent -- required before any AI analysis runs
CREATE TABLE consent_records (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    consent_type VARCHAR(64) NOT NULL, -- e.g. 'data_processing', 'image_analysis'
    granted BOOLEAN NOT NULL,
    ip_address VARCHAR(64),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------------------
-- Specialist Agent Registry (multi-agent framework)
-- ---------------------------------------------------------------------
CREATE TABLE agents (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    specialty_key VARCHAR(64) UNIQUE NOT NULL,   -- 'dental', 'ophthalmology', 'cardiology'
    display_name_en VARCHAR(128) NOT NULL,
    display_name_fa VARCHAR(128),
    display_name_ar VARCHAR(128),
    supported_inputs TEXT[] NOT NULL DEFAULT '{text}', -- {'text','image','audio'}
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    version VARCHAR(32) NOT NULL DEFAULT '0.1.0',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------------------
-- Cases (one consultation = one case, routed to one or more agents)
-- ---------------------------------------------------------------------
CREATE TYPE case_status AS ENUM ('draft', 'processing', 'completed', 'failed', 'under_review', 'reviewed');
CREATE TYPE urgency_level AS ENUM ('routine', 'soon', 'urgent_24h', 'emergency');

CREATE TABLE cases (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    patient_id UUID NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
    agent_id UUID NOT NULL REFERENCES agents(id),
    status case_status NOT NULL DEFAULT 'draft',
    input_language preferred_lang NOT NULL DEFAULT 'en',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Every piece of input (text / image / audio) tied to a case
CREATE TYPE input_kind AS ENUM ('text', 'image', 'audio');

CREATE TABLE case_inputs (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    case_id UUID NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
    kind input_kind NOT NULL,
    text_content TEXT,                  -- for 'text' or transcribed 'audio'
    storage_path VARCHAR(512),          -- object storage key, for 'image'/'audio'
    mime_type VARCHAR(64),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Structured AI output per case (decision-support, not a final diagnosis)
CREATE TABLE case_results (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    case_id UUID NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
    condition_probable VARCHAR(255),
    stage_estimate VARCHAR(255),        -- e.g. ICDAS-based stage for dental
    urgency urgency_level NOT NULL DEFAULT 'routine',
    confidence NUMERIC(4,3),            -- 0.000 - 1.000
    recommended_action TEXT,
    differential TEXT[],                -- alternative possibilities
    raw_model_output JSONB,             -- full structured JSON from the agent
    response_language preferred_lang NOT NULL DEFAULT 'en',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Human-in-the-loop review by a licensed clinician
CREATE TABLE clinician_reviews (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    case_id UUID NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
    clinician_id UUID NOT NULL REFERENCES users(id),
    agreed_with_ai BOOLEAN,
    notes TEXT,
    reviewed_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------------------
-- Appointments & Reminders
-- ---------------------------------------------------------------------
CREATE TABLE appointments (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    case_id UUID REFERENCES cases(id) ON DELETE SET NULL,
    patient_id UUID NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
    clinic_name VARCHAR(255),
    scheduled_at TIMESTAMPTZ,
    status VARCHAR(32) NOT NULL DEFAULT 'requested',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TYPE reminder_channel AS ENUM ('email', 'sms', 'whatsapp');
CREATE TYPE reminder_status AS ENUM ('pending', 'sent', 'failed', 'cancelled');

CREATE TABLE reminders (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    case_id UUID REFERENCES cases(id) ON DELETE SET NULL,
    appointment_id UUID REFERENCES appointments(id) ON DELETE SET NULL,
    channel reminder_channel NOT NULL DEFAULT 'email',
    template_key VARCHAR(64) NOT NULL,   -- e.g. 'follow_up_48h', 'appointment_reminder'
    scheduled_for TIMESTAMPTZ NOT NULL,
    status reminder_status NOT NULL DEFAULT 'pending',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------------------
-- RAG Knowledge Base (per-agent clinical reference chunks)
-- ---------------------------------------------------------------------
CREATE TABLE knowledge_chunks (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    agent_specialty VARCHAR(64) NOT NULL REFERENCES agents(specialty_key),
    source VARCHAR(255),                 -- citation/reference source
    content TEXT NOT NULL,
    embedding vector(1536),
    lang preferred_lang NOT NULL DEFAULT 'en',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------------------
-- Compliance: Audit log for every access/change to health data
-- ---------------------------------------------------------------------
CREATE TABLE audit_log (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    actor_user_id UUID REFERENCES users(id),
    action VARCHAR(128) NOT NULL,        -- e.g. 'case.view', 'case.create', 'image.upload'
    entity_type VARCHAR(64),
    entity_id UUID,
    metadata JSONB,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------------------
-- Indexes
-- ---------------------------------------------------------------------
CREATE INDEX idx_cases_patient ON cases(patient_id);
CREATE INDEX idx_cases_status ON cases(status);
CREATE INDEX idx_case_inputs_case ON case_inputs(case_id);
CREATE INDEX idx_case_results_case ON case_results(case_id);
CREATE INDEX idx_reminders_scheduled ON reminders(scheduled_for) WHERE status = 'pending';
CREATE INDEX idx_audit_actor ON audit_log(actor_user_id);
CREATE INDEX idx_knowledge_specialty ON knowledge_chunks(agent_specialty);

-- Seed the first agent
INSERT INTO agents (specialty_key, display_name_en, display_name_fa, display_name_ar, supported_inputs)
VALUES ('dental', 'Dental Assistant', 'دستیار دندان‌پزشکی', 'مساعد طب الأسنان', ARRAY['text','image','audio']);
