CREATE TABLE IF NOT EXISTS complaints (
    id INTEGER PRIMARY KEY AUTO_INCREMENT,
    title VARCHAR(255) NOT NULL,
    description TEXT NOT NULL,
    category VARCHAR(100) NOT NULL,
    priority ENUM('Low', 'Medium', 'High') NOT NULL,
    status ENUM('Open', 'In Progress', 'Resolved') NOT NULL DEFAULT 'Open',
    employee_name VARCHAR(150) NOT NULL,
    employee_initials VARCHAR(10) NOT NULL,
    attachment VARCHAR(255),
    created_at DATETIME NOT NULL,
    updated_at DATETIME NULL
)