"""Display names used across the app, so every page calls things the same.

Internal keys (service IRIs, overview tool keys, environment variables)
stay unchanged; only what the visitor reads comes from here.
"""

# Evaluation services, in the app's display order.
FAIR_CHECKER = "FAIR-Checker"
FAIR_CHAMPION = "FAIR Champion"
F_UJI = "F-UJI"
SERVICES = (FAIR_CHECKER, FAIR_CHAMPION, F_UJI)

# The triplestore product.
STORE_NAME = "Oxigraph"
