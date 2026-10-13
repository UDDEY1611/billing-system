def is_valid_phone(phone: str) -> bool:
    return phone.isdigit() and 10 <= len(phone) <= 15
