# config.py
import os

testing = False  # Set to False in production
fuji_testing = True # Set to False in production

# Public demo mode (env DEMO=1): hides the AI chat page, the triplestore
# upload section and the development-only options. The SPARQL explorer stays
# available but only through the read-only guard (sparql_guard.safe_query).
demo = os.getenv("DEMO", "").strip().lower() in ("1", "true", "yes")
