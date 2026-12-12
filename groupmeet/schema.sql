CREATE TABLE IF NOT EXISTS research_directions (
    id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(80) NOT NULL UNIQUE,
    description TEXT NOT NULL,
    created_at DATETIME NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS users (
    id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
    username VARCHAR(80) COLLATE utf8mb4_bin NOT NULL UNIQUE,
    name VARCHAR(80) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    role ENUM('teacher','student') NOT NULL,
    mentor_type ENUM('primary','assistant') NOT NULL DEFAULT 'primary',
    academic_title VARCHAR(16) NULL,
    is_organizer TINYINT NOT NULL DEFAULT 0,
    master_organizer TINYINT NOT NULL DEFAULT 0,
    student_no VARCHAR(32) COLLATE utf8mb4_bin NULL UNIQUE,
    entry_year INT NULL,
    study_level VARCHAR(12) NULL,
    college VARCHAR(120) NULL,
    degree_type VARCHAR(16) NULL,
    major VARCHAR(120) NOT NULL DEFAULT '',
    major_field VARCHAR(120) NOT NULL DEFAULT '',
    account_status VARCHAR(12) NOT NULL DEFAULT 'active',
    auth_version INT NOT NULL DEFAULT 0,
    direction_id INT NULL,
    FOREIGN KEY (direction_id) REFERENCES research_directions(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS student_mentors (
    student_id INT NOT NULL PRIMARY KEY,
    mentor_id INT NOT NULL,
    assigned_by INT NOT NULL,
    updated_at DATETIME NOT NULL,
    INDEX idx_student_mentor (mentor_id),
    FOREIGN KEY (student_id) REFERENCES users(id),
    FOREIGN KEY (mentor_id) REFERENCES users(id),
    FOREIGN KEY (assigned_by) REFERENCES users(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS busy_periods (
    id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    kind ENUM('course','travel','other') NOT NULL,
    title VARCHAR(120) NOT NULL,
    repeat_weekly TINYINT NOT NULL DEFAULT 0,
    weekday TINYINT NULL,
    start_at DATETIME NOT NULL,
    end_at DATETIME NOT NULL,
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    INDEX busy_by_user_date (user_id,start_at,end_at),
    FOREIGN KEY (user_id) REFERENCES users(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS student_research (
    id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
    student_id INT NOT NULL,
    kind ENUM('paper','patent') NOT NULL,
    status VARCHAR(16) NOT NULL,
    title VARCHAR(200) NOT NULL,
    venue VARCHAR(200) NOT NULL DEFAULT '',
    reference_no VARCHAR(120) NOT NULL DEFAULT '',
    record_date DATE NULL,
    notes TEXT NOT NULL,
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    INDEX research_by_student (student_id,kind,status),
    FOREIGN KEY (student_id) REFERENCES users(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS weekly_templates (
    id INT AUTO_INCREMENT PRIMARY KEY,
    owner_id INT NOT NULL,
    title VARCHAR(120) NOT NULL,
    location VARCHAR(120) NOT NULL,
    config_json TEXT NOT NULL,
    next_date DATE NOT NULL,
    last_error VARCHAR(500) NOT NULL DEFAULT '',
    enabled TINYINT NOT NULL DEFAULT 1,
    FOREIGN KEY (owner_id) REFERENCES users(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS meetings (
    id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
    title VARCHAR(120) NOT NULL,
    location VARCHAR(120) NOT NULL,
    organizer_id INT NOT NULL,
    publisher_id INT NULL,
    recorder_id INT NULL,
    status ENUM('draft','collecting','published','ended','archived','cancelled') NOT NULL,
    start_at DATETIME NOT NULL,
    end_at DATETIME NOT NULL,
    schedule_source ENUM('manual','scheduled') NOT NULL DEFAULT 'manual',
    schedule_revision INT NOT NULL DEFAULT 1,
    meeting_type VARCHAR(16) NULL,
    direction_ids_json TEXT NULL,
    created_at DATETIME NOT NULL,
    direction_id INT NULL,
    weekly_template_id INT NULL,
    occurrence_date DATE NULL,
    UNIQUE KEY weekly_occurrence (weekly_template_id,occurrence_date),
    FOREIGN KEY (direction_id) REFERENCES research_directions(id),
    FOREIGN KEY (weekly_template_id) REFERENCES weekly_templates(id),
    CONSTRAINT fk_meeting_recorder FOREIGN KEY (recorder_id) REFERENCES users(id),
    CONSTRAINT fk_meeting_publisher FOREIGN KEY (publisher_id) REFERENCES users(id),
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

CREATE TABLE IF NOT EXISTS report_literature (
 id INT NOT NULL AUTO_INCREMENT PRIMARY KEY, report_id INT NOT NULL,
 title VARCHAR(500) NOT NULL, authors VARCHAR(500) NOT NULL, publication_year VARCHAR(4) NOT NULL,
 doi VARCHAR(200) NOT NULL, source_url TEXT NOT NULL, record_type ENUM('background','read') NOT NULL,
 read_date DATE NULL, reading_notes TEXT NOT NULL, created_at DATETIME NOT NULL,
 CONSTRAINT fk_literature_report FOREIGN KEY (report_id) REFERENCES reports(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS availability_rounds (
 id INT NOT NULL AUTO_INCREMENT PRIMARY KEY, meeting_id INT NOT NULL, ranges_json TEXT NOT NULL,
 duration_minutes INT NOT NULL, deadline DATETIME NOT NULL, created_at DATETIME NOT NULL,
 CONSTRAINT fk_round_meeting FOREIGN KEY (meeting_id) REFERENCES meetings(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS availability_answers (
 round_id INT NOT NULL, user_id INT NOT NULL, free_json TEXT NOT NULL, submitted_at DATETIME NOT NULL,
 PRIMARY KEY (round_id,user_id),
 CONSTRAINT fk_answer_round FOREIGN KEY (round_id) REFERENCES availability_rounds(id),
 CONSTRAINT fk_answer_user FOREIGN KEY (user_id) REFERENCES users(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS meeting_audit (
 id INT NOT NULL AUTO_INCREMENT PRIMARY KEY, meeting_id INT NOT NULL, kind VARCHAR(20) NOT NULL,
 old_json TEXT NOT NULL, new_json TEXT NOT NULL, reason TEXT NOT NULL, operator_id INT NOT NULL, created_at DATETIME NOT NULL,
 CONSTRAINT fk_audit_meeting FOREIGN KEY (meeting_id) REFERENCES meetings(id),
 CONSTRAINT fk_audit_user FOREIGN KEY (operator_id) REFERENCES users(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS leaves (
 id INT NOT NULL AUTO_INCREMENT PRIMARY KEY, meeting_id INT NOT NULL, schedule_revision INT NOT NULL, user_id INT NOT NULL,
 status ENUM('pending','approved','rejected','withdrawn') NOT NULL,
 source ENUM('student_application','teacher_record') NOT NULL,
 reason TEXT NOT NULL, teacher_note TEXT NOT NULL, reviewer_id INT NULL,
 created_at DATETIME NOT NULL, updated_at DATETIME NOT NULL,
 UNIQUE KEY unique_leave (meeting_id,schedule_revision,user_id),
 CONSTRAINT fk_leave_meeting FOREIGN KEY (meeting_id) REFERENCES meetings(id),
 CONSTRAINT fk_leave_user FOREIGN KEY (user_id) REFERENCES users(id),
 CONSTRAINT fk_leave_reviewer FOREIGN KEY (reviewer_id) REFERENCES users(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS attendance (
 meeting_id INT NOT NULL, schedule_revision INT NOT NULL, user_id INT NOT NULL, arrived TINYINT NOT NULL,
 checked_by INT NOT NULL, checked_at DATETIME NOT NULL,
 PRIMARY KEY (meeting_id,schedule_revision,user_id),
 CONSTRAINT fk_att_meeting FOREIGN KEY (meeting_id) REFERENCES meetings(id),
 CONSTRAINT fk_att_user FOREIGN KEY (user_id) REFERENCES users(id),
 CONSTRAINT fk_att_checker FOREIGN KEY (checked_by) REFERENCES users(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS attendance_corrections (
 id INT NOT NULL AUTO_INCREMENT PRIMARY KEY, meeting_id INT NOT NULL, schedule_revision INT NOT NULL, user_id INT NOT NULL,
 target ENUM('arrival','leave') NOT NULL, old_json TEXT NOT NULL, new_json TEXT NOT NULL,
 reason TEXT NOT NULL, operator_id INT NOT NULL, created_at DATETIME NOT NULL,
 CONSTRAINT fk_correct_meeting FOREIGN KEY (meeting_id) REFERENCES meetings(id),
 CONSTRAINT fk_correct_user FOREIGN KEY (user_id) REFERENCES users(id),
 CONSTRAINT fk_correct_operator FOREIGN KEY (operator_id) REFERENCES users(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS archive_records (
 meeting_id INT NOT NULL PRIMARY KEY, snapshot_json LONGTEXT NOT NULL, operator_id INT NOT NULL, created_at DATETIME NOT NULL,
 CONSTRAINT fk_archive_meeting FOREIGN KEY (meeting_id) REFERENCES meetings(id),
 CONSTRAINT fk_archive_user FOREIGN KEY (operator_id) REFERENCES users(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS meeting_notes (
 meeting_id INT NOT NULL PRIMARY KEY, body TEXT NOT NULL, operator_id INT NOT NULL, updated_at DATETIME NOT NULL,
 CONSTRAINT fk_notes_meeting FOREIGN KEY (meeting_id) REFERENCES meetings(id),
 CONSTRAINT fk_notes_user FOREIGN KEY (operator_id) REFERENCES users(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS meeting_assets (
 id INT NOT NULL AUTO_INCREMENT PRIMARY KEY, meeting_id INT NOT NULL,
 stored_name VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL UNIQUE,
 original_name VARCHAR(180) NOT NULL, size_bytes INT NOT NULL, operator_id INT NOT NULL, created_at DATETIME NOT NULL,
 CONSTRAINT fk_asset_meeting FOREIGN KEY (meeting_id) REFERENCES meetings(id),
 CONSTRAINT fk_asset_user FOREIGN KEY (operator_id) REFERENCES users(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS notifications (
 id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
 user_id INT NOT NULL,
 event_key VARCHAR(180) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
 title VARCHAR(120) NOT NULL,
 body TEXT NOT NULL,
 target_url VARCHAR(255) NOT NULL,
 created_at DATETIME NOT NULL,
 read_at DATETIME NULL,
    deleted_at DATETIME NULL,
 UNIQUE KEY unique_notification (user_id,event_key),
 KEY notification_inbox (user_id,read_at,id),
 CONSTRAINT fk_notification_user FOREIGN KEY (user_id) REFERENCES users(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS recorded_guidance (
 id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
 meeting_id INT NOT NULL, report_id INT NOT NULL, teacher_id INT NOT NULL, recorded_by INT NOT NULL,
 body TEXT NOT NULL, task_title VARCHAR(160) NOT NULL, requirement TEXT NOT NULL, due_date DATE NULL,
 status ENUM('pending','returned','confirmed') NOT NULL DEFAULT 'pending',
 version INT NOT NULL DEFAULT 1, review_note TEXT NOT NULL, comment_id INT NULL UNIQUE,
 created_at DATETIME NOT NULL, updated_at DATETIME NOT NULL, confirmed_at DATETIME NULL,
 history_json LONGTEXT NOT NULL,
 INDEX guidance_by_meeting (meeting_id,status),
 FOREIGN KEY (meeting_id) REFERENCES meetings(id),
 FOREIGN KEY (report_id) REFERENCES reports(id),
 FOREIGN KEY (teacher_id) REFERENCES users(id),
 FOREIGN KEY (recorded_by) REFERENCES users(id),
 FOREIGN KEY (comment_id) REFERENCES comments(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS meeting_agendas (
    meeting_id INT PRIMARY KEY,
    version INT NOT NULL,
    entries_json TEXT NOT NULL,
    acknowledgements_json TEXT NOT NULL,
    FOREIGN KEY (meeting_id) REFERENCES meetings(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
