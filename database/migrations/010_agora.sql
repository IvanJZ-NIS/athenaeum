-- Apply after migration 009. Public cache and private learner preferences.
USE athenaeum;

CREATE TABLE IF NOT EXISTS news_sources (
    source_id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    source_key VARCHAR(48) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    name VARCHAR(120) NOT NULL,
    source_type ENUM('RSS','Atom') NOT NULL,
    website_url VARCHAR(512) NOT NULL,
    feed_url VARCHAR(512) NOT NULL,
    category VARCHAR(48) NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    etag VARCHAR(255),
    last_modified VARCHAR(255),
    last_fetched_at DATETIME,
    last_successful_fetch_at DATETIME,
    UNIQUE KEY uq_news_source_key (source_key)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS user_news_sources (
    user_id INT UNSIGNED NOT NULL,
    source_id INT UNSIGNED NOT NULL,
    is_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_requested_at DATETIME,
    PRIMARY KEY (user_id, source_id),
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE,
    FOREIGN KEY (source_id) REFERENCES news_sources(source_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS news_items (
    item_id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    source_id INT UNSIGNED NOT NULL,
    entry_key BINARY(32) NOT NULL,
    title VARCHAR(250) NOT NULL,
    url VARCHAR(2048) NOT NULL,
    excerpt VARCHAR(280),
    content_type ENUM('Article','Video') NOT NULL DEFAULT 'Article',
    published_at DATETIME,
    fetched_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uq_news_entry (source_id, entry_key),
    INDEX idx_news_publication (source_id, published_at, item_id),
    FOREIGN KEY (source_id) REFERENCES news_sources(source_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS news_bookmarks (
    bookmark_id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    user_id INT UNSIGNED NOT NULL,
    title VARCHAR(150) NOT NULL,
    url VARCHAR(2048) NOT NULL,
    url_key BINARY(32) NOT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uq_news_bookmark (user_id, url_key),
    INDEX idx_news_bookmark_recent (user_id, created_at, bookmark_id),
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

INSERT INTO news_sources (source_key, name, source_type, website_url, feed_url, category)
VALUES ('nasa-news','NASA News Releases','RSS','https://www.nasa.gov/news-release/',
        'https://www.nasa.gov/news-release/feed/','Science'),
       ('python-insider','Python Insider','RSS','https://blog.python.org/',
        'https://blog.python.org/rss.xml','Programming')
ON DUPLICATE KEY UPDATE source_key=news_sources.source_key;
