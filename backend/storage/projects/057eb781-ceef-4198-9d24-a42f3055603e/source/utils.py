def calculate_discount(price: float, discount: float) -> float:
    if price < 0 or discount < 0 or discount > 1.0:
        raise ValueError("Invalid price or discount")
    return price * (1.0 - discount)
