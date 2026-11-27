-- Frozen PostgreSQL schema at 20261019_0006. Do not regenerate for later model changes.


CREATE TABLE audit_events (
	id VARCHAR(36) NOT NULL,
	user_id VARCHAR(36),
	event_type VARCHAR(80) NOT NULL,
	outcome VARCHAR(20) NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (id)
)

;


CREATE TABLE auth_attempts (
	key VARCHAR(64) NOT NULL,
	bucket INTEGER NOT NULL,
	attempts INTEGER NOT NULL,
	expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (key, bucket)
)

;


CREATE TABLE cima_documents (
	id VARCHAR(36) NOT NULL,
	nregistro VARCHAR(40) NOT NULL,
	document_type VARCHAR(30) NOT NULL,
	source_url TEXT NOT NULL,
	content_hash VARCHAR(64) NOT NULL,
	extracted_text TEXT NOT NULL,
	fetched_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_cima_document UNIQUE (nregistro, document_type)
)

;


CREATE TABLE users (
	id VARCHAR(36) NOT NULL,
	email VARCHAR(254) NOT NULL,
	display_name VARCHAR(120) NOT NULL,
	password_hash TEXT NOT NULL,
	role VARCHAR(20) NOT NULL,
	timezone VARCHAR(80) NOT NULL,
	is_active BOOLEAN NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (id)
)

;


CREATE TABLE data_deletion_requests (
	id VARCHAR(36) NOT NULL,
	user_id VARCHAR(36) NOT NULL,
	status VARCHAR(20) NOT NULL,
	requested_at TIMESTAMP WITH TIME ZONE NOT NULL,
	completed_at TIMESTAMP WITH TIME ZONE,
	PRIMARY KEY (id),
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
)

;


CREATE TABLE idempotency_keys (
	user_id VARCHAR(36) NOT NULL,
	key VARCHAR(100) NOT NULL,
	action VARCHAR(20),
	resource_id VARCHAR(36) NOT NULL,
	request_hash VARCHAR(64),
	response_payload JSON,
	created_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (user_id, key),
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
)

;


CREATE TABLE notification_preferences (
	user_id VARCHAR(36) NOT NULL,
	enabled BOOLEAN NOT NULL,
	reminder_minutes_before INTEGER NOT NULL,
	polling_interval_seconds INTEGER NOT NULL,
	timezone VARCHAR(80) NOT NULL,
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (user_id),
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
)

;


CREATE TABLE password_reset_codes (
	id VARCHAR(36) NOT NULL,
	user_id VARCHAR(36) NOT NULL,
	code_hash VARCHAR(64) NOT NULL,
	expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
	used_at TIMESTAMP WITH TIME ZONE,
	created_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
)

;


CREATE TABLE prescription_scans (
	id VARCHAR(36) NOT NULL,
	user_id VARCHAR(36) NOT NULL,
	source_type VARCHAR(20) NOT NULL,
	ocr_text TEXT,
	confidence FLOAT NOT NULL,
	manual_review_status VARCHAR(20) NOT NULL,
	warnings JSON NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE NOT NULL,
	confirmed_at TIMESTAMP WITH TIME ZONE,
	PRIMARY KEY (id),
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
)

;


CREATE TABLE privacy_preferences (
	user_id VARCHAR(36) NOT NULL,
	retain_prescription_originals BOOLEAN NOT NULL,
	retain_chat_history BOOLEAN NOT NULL,
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (user_id),
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
)

;


CREATE TABLE push_subscriptions (
	id VARCHAR(36) NOT NULL,
	session_id VARCHAR(36),
	user_id VARCHAR(36) NOT NULL,
	endpoint TEXT NOT NULL,
	p256dh TEXT NOT NULL,
	auth TEXT NOT NULL,
	user_agent TEXT,
	created_at TIMESTAMP WITH TIME ZONE NOT NULL,
	last_used_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE,
	UNIQUE (endpoint)
)

;


CREATE TABLE recovery_codes (
	id VARCHAR(36) NOT NULL,
	user_id VARCHAR(36) NOT NULL,
	code_hash VARCHAR(64) NOT NULL,
	used_at TIMESTAMP WITH TIME ZONE,
	created_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
)

;


CREATE TABLE refresh_sessions (
	id VARCHAR(36) NOT NULL,
	user_id VARCHAR(36) NOT NULL,
	token_hash VARCHAR(64) NOT NULL,
	expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE NOT NULL,
	revoked_at TIMESTAMP WITH TIME ZONE,
	PRIMARY KEY (id),
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE,
	UNIQUE (token_hash)
)

;


CREATE TABLE treatments (
	id VARCHAR(36) NOT NULL,
	user_id VARCHAR(36) NOT NULL,
	medicine_name VARCHAR(300) NOT NULL,
	nregistro VARCHAR(40),
	dosage_text VARCHAR(300) NOT NULL,
	instructions TEXT,
	start_date DATE NOT NULL,
	end_date DATE NOT NULL,
	frequency_type VARCHAR(30) NOT NULL,
	frequency_value INTEGER,
	times_per_day INTEGER,
	specific_times JSON NOT NULL,
	status VARCHAR(20) NOT NULL,
	source VARCHAR(20) NOT NULL,
	reminder_enabled BOOLEAN NOT NULL,
	reminder_minutes_before INTEGER NOT NULL,
	timezone VARCHAR(80) NOT NULL,
	version INTEGER NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
)

;


CREATE TABLE doses (
	id VARCHAR(36) NOT NULL,
	user_id VARCHAR(36) NOT NULL,
	treatment_id VARCHAR(36) NOT NULL,
	medicine_name VARCHAR(300) NOT NULL,
	dosage_text VARCHAR(300) NOT NULL,
	instructions TEXT,
	scheduled_at TIMESTAMP WITH TIME ZONE NOT NULL,
	status VARCHAR(20) NOT NULL,
	taken_at TIMESTAMP WITH TIME ZONE,
	notes TEXT,
	notification_scheduled BOOLEAN NOT NULL,
	notification_sent BOOLEAN NOT NULL,
	notification_sent_at TIMESTAMP WITH TIME ZONE,
	version INTEGER NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_dose_schedule UNIQUE (treatment_id, scheduled_at),
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE,
	FOREIGN KEY(treatment_id) REFERENCES treatments (id) ON DELETE CASCADE
)

;


CREATE TABLE prescription_items (
	id VARCHAR(36) NOT NULL,
	prescription_id VARCHAR(36) NOT NULL,
	medicine_name VARCHAR(300),
	dosage VARCHAR(300),
	frequency VARCHAR(300),
	duration VARCHAR(300),
	instructions TEXT,
	confidence FLOAT NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(prescription_id) REFERENCES prescription_scans (id) ON DELETE CASCADE
)

;


CREATE TABLE notification_deliveries (
	id VARCHAR(36) NOT NULL,
	user_id VARCHAR(36) NOT NULL,
	dose_id VARCHAR(36) NOT NULL,
	subscription_id VARCHAR(36) NOT NULL,
	status VARCHAR(20) NOT NULL,
	attempted_at TIMESTAMP WITH TIME ZONE,
	error TEXT,
	attempt_count INTEGER DEFAULT '0' NOT NULL,
	next_attempt_at TIMESTAMP WITH TIME ZONE,
	lease_token VARCHAR(36),
	lease_expires_at TIMESTAMP WITH TIME ZONE,
	sent_at TIMESTAMP WITH TIME ZONE,
	PRIMARY KEY (id),
	CONSTRAINT uq_delivery_dose_subscription UNIQUE (dose_id, subscription_id),
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE,
	FOREIGN KEY(dose_id) REFERENCES doses (id) ON DELETE CASCADE,
	FOREIGN KEY(subscription_id) REFERENCES push_subscriptions (id) ON DELETE CASCADE
)

;


CREATE TABLE notification_local_receipts (
	user_id VARCHAR(36) NOT NULL,
	dose_id VARCHAR(36) NOT NULL,
	device_id VARCHAR(36) NOT NULL,
	claim_token VARCHAR(36) NOT NULL,
	lease_expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
	sent_at TIMESTAMP WITH TIME ZONE,
	PRIMARY KEY (user_id, dose_id, device_id),
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE,
	FOREIGN KEY(dose_id) REFERENCES doses (id) ON DELETE CASCADE
)

;

CREATE INDEX ix_audit_events_user_id ON audit_events (user_id);

CREATE INDEX ix_auth_attempts_expires_at ON auth_attempts (expires_at);

CREATE INDEX ix_cima_documents_nregistro ON cima_documents (nregistro);

CREATE UNIQUE INDEX ix_users_email ON users (email);

CREATE INDEX ix_data_deletion_requests_user_id ON data_deletion_requests (user_id);

CREATE INDEX ix_password_reset_codes_code_hash ON password_reset_codes (code_hash);

CREATE INDEX ix_password_reset_codes_expires_at ON password_reset_codes (expires_at);

CREATE INDEX ix_password_reset_codes_user_id ON password_reset_codes (user_id);

CREATE INDEX ix_prescription_drafts_created_at ON prescription_scans (created_at) WHERE manual_review_status = 'draft';

CREATE INDEX ix_prescription_scans_user_id ON prescription_scans (user_id);

CREATE INDEX ix_push_subscriptions_session_id ON push_subscriptions (session_id);

CREATE INDEX ix_push_subscriptions_user_id ON push_subscriptions (user_id);

CREATE INDEX ix_recovery_codes_user_id ON recovery_codes (user_id);

CREATE INDEX ix_refresh_sessions_user_id ON refresh_sessions (user_id);

CREATE INDEX ix_treatments_user_id ON treatments (user_id);

CREATE INDEX ix_doses_scheduled_at ON doses (scheduled_at);

CREATE INDEX ix_doses_treatment_id ON doses (treatment_id);

CREATE INDEX ix_doses_user_due_notification ON doses (user_id, scheduled_at) WHERE status = 'pending' AND notification_scheduled = true AND notification_sent = false;

CREATE INDEX ix_doses_user_id ON doses (user_id);

CREATE INDEX ix_doses_user_pending_scheduled_at ON doses (user_id, scheduled_at) WHERE status = 'pending';

CREATE INDEX ix_doses_user_scheduled_at ON doses (user_id, scheduled_at);

CREATE INDEX ix_prescription_items_prescription_id ON prescription_items (prescription_id);

CREATE INDEX ix_notification_deliveries_dose_id ON notification_deliveries (dose_id);

CREATE INDEX ix_notification_deliveries_subscription_id ON notification_deliveries (subscription_id);

CREATE INDEX ix_notification_deliveries_user_id ON notification_deliveries (user_id);

CREATE INDEX ix_notification_delivery_ready ON notification_deliveries (next_attempt_at, lease_expires_at) WHERE status IN ('queued', 'retry', 'sending', 'pending');
