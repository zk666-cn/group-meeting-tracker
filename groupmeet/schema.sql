CREATE TABLE IF NOT EXISTS users (
    id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
    username VARCHAR(80) COLLATE utf8mb4_bin NOT NULL UNIQUE,
    name VARCHAR(80) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    role ENUM('teacher','student') NOT NULL,
    is_organizer TINYINT NOT NULL DEFAULT 0,
    student_no VARCHAR(32) COLLATE utf8mb4_bin NULL UNIQUE,
    entry_year INT NULL,
    study_level VARCHAR(12) NULL,
    account_status VARCHAR(12) NOT NULL DEFAULT 'active'
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS meetings (
    id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
    title VARCHAR(120) NOT NULL,
    location VARCHAR(120) NOT NULL,
    organizer_id INT NOT NULL,
    status ENUM('draft','collecting','published','ended','archived') NOT NULL,
    start_at DATETIME NOT NULL,
    end_at DATETIME NOT NULL,
    schedule_source ENUM('manual','scheduled') NOT NULL DEFAULT 'manual',
    schedule_revision INT NOT NULL DEFAULT 1,
    created_at DATETIME NOT NULL,
    CONSTRAINT fk_meeting_organizer FOREIGN KEY (organizer_id) REFERENCES users(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS invitations (
    meeting_id INT NOT NULL,
    user_id INT NOT NULL,
    required TINYINT NOT NULL DEFAULT 0,
    reporter TINYINT NOT NULL DEFAULT 0,
    ppt_required TINYINT NOT NULL DEFAULT 0,
    PRIMARY KEY (meeting_id,user_id),
    CONSTRAINT fk_invitation_meeting FOREIGN KEY (meeting_id) REFERENCES meetings(id),
    CONSTRAINT fk_invitation_user FOREIGN KEY (user_id) REFERENCES users(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS reports (
    id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
    meeting_id INT NOT NULL,
    author_id INT NOT NULL,
    title VARCHAR(160) NOT NULL,
    abstract TEXT NOT NULL,
    progress TEXT NOT NULL,
    problems TEXT NOT NULL,
    next_plan TEXT NOT NULL,
    shared TINYINT NOT NULL DEFAULT 0,
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    UNIQUE KEY unique_report_author (meeting_id,author_id),
    KEY reports_by_author (author_id,meeting_id),
    CONSTRAINT fk_report_invitation FOREIGN KEY (meeting_id,author_id) REFERENCES invitations(meeting_id,user_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS comments (
    id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
    report_id INT NOT NULL,
    teacher_id INT NOT NULL,
    body TEXT NOT NULL,
    after_archive TINYINT NOT NULL,
    created_at DATETIME NOT NULL,
    CONSTRAINT fk_comment_report FOREIGN KEY (report_id) REFERENCES reports(id),
    CONSTRAINT fk_comment_teacher FOREIGN KEY (teacher_id) REFERENCES users(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS tasks (
    id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
    comment_id INT NOT NULL,
    owner_id INT NOT NULL,
    title VARCHAR(160) NOT NULL,
    requirement TEXT NOT NULL,
    due_date DATE NOT NULL,
    status ENUM('pending','active','review','done') NOT NULL DEFAULT 'pending',
    created_at DATETIME NOT NULL,
    KEY tasks_by_owner (owner_id,status),
    CONSTRAINT fk_task_comment FOREIGN KEY (comment_id) REFERENCES comments(id),
    CONSTRAINT fk_task_owner FOREIGN KEY (owner_id) REFERENCES users(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS task_updates (
    id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
    task_id INT NOT NULL,
    author_id INT NOT NULL,
    kind ENUM('start','progress','submit','return','approve') NOT NULL,
    body TEXT NOT NULL,
    submission_id INT NULL,
    related_report_id INT NULL,
    created_at DATETIME NOT NULL,
    UNIQUE KEY one_review_per_submission (submission_id),
    KEY updates_by_task (task_id,id),
    CONSTRAINT fk_update_task FOREIGN KEY (task_id) REFERENCES tasks(id),
    CONSTRAINT fk_update_author FOREIGN KEY (author_id) REFERENCES users(id),
    CONSTRAINT fk_update_submission FOREIGN KEY (submission_id) REFERENCES task_updates(id),
    CONSTRAINT fk_update_report FOREIGN KEY (related_report_id) REFERENCES reports(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS attachments (
    id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
    report_id INT NULL,
    update_id INT NULL,
    stored_name VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL UNIQUE,
    original_name VARCHAR(180) NOT NULL,
    size_bytes INT NOT NULL,
    created_at DATETIME NOT NULL,
    CONSTRAINT fk_attachment_report FOREIGN KEY (report_id) REFERENCES reports(id),
    CONSTRAINT fk_attachment_update FOREIGN KEY (update_id) REFERENCES task_updates(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


CREATE TABLE IF NOT EXISTS registration_settings (
    id INT NOT NULL PRIMARY KEY,
    enabled TINYINT NOT NULL DEFAULT 0,
    group_name VARCHAR(80) NULL,
    invite_code VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NULL,
    updated_by INT NULL,
    updated_at DATETIME NULL,
    CONSTRAINT fk_registration_teacher FOREIGN KEY (updated_by) REFERENCES users(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS meeting_guests (
    id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
    meeting_id INT NOT NULL,
    name VARCHAR(80) NOT NULL,
    affiliation VARCHAR(120) NOT NULL DEFAULT '',
    CONSTRAINT fk_guest_meeting FOREIGN KEY (meeting_id) REFERENCES meetings(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS report_feedback (
    id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
    report_id INT NOT NULL,
    author_id INT NOT NULL,
    kind ENUM('peer','expert') NOT NULL,
    guest_id INT NULL,
    body TEXT NOT NULL,
    created_at DATETIME NOT NULL,
    CONSTRAINT fk_feedback_report FOREIGN KEY (report_id) REFERENCES reports(id),
    CONSTRAINT fk_feedback_author FOREIGN KEY (author_id) REFERENCES users(id),
    CONSTRAINT fk_feedback_guest FOREIGN KEY (guest_id) REFERENCES meeting_guests(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
