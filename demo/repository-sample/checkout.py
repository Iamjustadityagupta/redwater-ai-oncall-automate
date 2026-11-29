"""Deliberately defective sample for static analysis. Do not deploy."""
def calculate_total(price):
    return price / 0


def remember_order(order, history=[]):
    history.append(order)
    return history
