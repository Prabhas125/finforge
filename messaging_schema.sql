-- Additive migration. No existing table or account is removed.
CREATE TABLE IF NOT EXISTS conversations (
 conversation_id BIGINT UNSIGNED PRIMARY KEY,
 participant_one_id VARCHAR(50) NOT NULL,
 participant_two_id VARCHAR(50) NOT NULL,
 created_at DATETIME(6) NOT NULL,
 updated_at DATETIME(6) NOT NULL,
 conversation_status VARCHAR(20) NOT NULL,
 app_data JSON NOT NULL,
 UNIQUE KEY uq_conversation_pair (participant_one_id,participant_two_id),
 KEY idx_conversation_second (participant_two_id,updated_at),
 FOREIGN KEY (participant_one_id) REFERENCES users(id),
 FOREIGN KEY (participant_two_id) REFERENCES users(id),
 CONSTRAINT ck_conversation_order_bytes CHECK (CAST(participant_one_id AS BINARY) < CAST(participant_two_id AS BINARY))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS messages (
 message_id BIGINT UNSIGNED PRIMARY KEY,
 conversation_id BIGINT UNSIGNED NOT NULL,
 sender_user_id VARCHAR(50) NOT NULL,
 receiver_user_id VARCHAR(50) NOT NULL,
 client_nonce VARCHAR(64) NOT NULL,
 message_content TEXT NOT NULL,
 sent_at DATETIME(6) NOT NULL,
 delivered_at DATETIME(6) NULL,
 read_at DATETIME(6) NULL,
 message_status VARCHAR(20) NOT NULL,
 app_data JSON NOT NULL,
 UNIQUE KEY uq_message_request (conversation_id,sender_user_id,client_nonce),
 KEY idx_message_history (conversation_id,message_id),
 KEY idx_message_unread (receiver_user_id,read_at,message_id),
 FOREIGN KEY (conversation_id) REFERENCES conversations(conversation_id),
 FOREIGN KEY (sender_user_id) REFERENCES users(id),
 FOREIGN KEY (receiver_user_id) REFERENCES users(id),
 CHECK (sender_user_id <> receiver_user_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS chat_notifications (
 notification_id BIGINT UNSIGNED PRIMARY KEY,
 message_id BIGINT UNSIGNED NOT NULL,
 receiver_user_id VARCHAR(50) NOT NULL,
 delivery_status VARCHAR(20) NOT NULL,
 created_at DATETIME(6) NOT NULL,
 updated_at DATETIME(6) NOT NULL,
 app_data JSON NOT NULL,
 UNIQUE KEY uq_message_notification (message_id),
 KEY idx_notification_queue (delivery_status,notification_id),
 FOREIGN KEY (message_id) REFERENCES messages(message_id),
 FOREIGN KEY (receiver_user_id) REFERENCES users(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS chat_audit (
 audit_id BIGINT UNSIGNED PRIMARY KEY,
 conversation_id BIGINT UNSIGNED NOT NULL,
 actor_id VARCHAR(50) NOT NULL,
 event_type VARCHAR(40) NOT NULL,
 created_at DATETIME(6) NOT NULL,
 app_data JSON NOT NULL,
 KEY idx_chat_audit_conversation (conversation_id,audit_id),
 FOREIGN KEY (conversation_id) REFERENCES conversations(conversation_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
