CREATE TABLE IF NOT EXISTS application_state (
    id TINYINT UNSIGNED NOT NULL PRIMARY KEY,
    revision BIGINT UNSIGNED NOT NULL,
    state JSON NOT NULL,
    CONSTRAINT one_application_state CHECK (id = 1)
) ENGINE=InnoDB;
