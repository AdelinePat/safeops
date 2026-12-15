register_user_schema = {
    "type": "object",
    "properties": {
        "username": {"type": "string", "minLength": 1, "maxLength": 128},
        "password": {"type": "string", "minLength": 12, "maxLength": 128},
        "email": {"type": "string", "minLength": 1, "maxLength": 128}
    },
    "required": ["username", "password", "email"]
}

login_user_schema = {
    "type": "object",
    "properties": {
        "username": {"type": "string", "minLength": 1, "maxLength": 128},
        "password": {"type": "string", "minLength": 12, "maxLength": 128}
    },
    "required": ["username", "password"]
}

update_email_schema = {
    "type": "object",
    "properties": {
        "email": {"type": "string", "minLength": 1, "maxLength": 128}
    },
    "required": ["email"]
}

add_book_schema = {
    "type": "object",
    "properties": {
        "book_title": {"type": "string", "minLength": 1, "maxLength": 128},
        "secret": {"type": "string", "minLength": 1, "maxLength": 128}
    },
    "required": ["book_title", "secret"]
}

update_password_schema = {
    "type": "object",
    "properties": {
        "password": {"type": "string", "minLength": 12, "maxLength": 128},
        "old_password": {"type": "string", "minLength": 12, "maxLength": 128}
    },
    "required": ["old_password", "password"]
}
