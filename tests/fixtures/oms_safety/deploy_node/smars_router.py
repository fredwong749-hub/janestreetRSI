"""Fixture: the code a trading node runs (deploy-gate tests hash it)."""


def route_parent_order(order):
    return [order]


def rlp_handler(order):
    return order
