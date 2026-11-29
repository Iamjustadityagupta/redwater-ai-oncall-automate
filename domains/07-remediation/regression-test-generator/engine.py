def checkout_cases():
    return [{"payload":{"items":[{"unit_price_cents":250}]},"expected_total":250},{"payload":{"items":[{"unit_price_cents":250,"quantity":2}]},"expected_total":500}]
