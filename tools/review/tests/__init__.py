import os
import tempfile

# The fixtures are projects of their own, so this repo's roadmap and records stay out of them. Tests that are about
# those set DASHBOARD_HOME to a folder of their own.
os.environ["DASHBOARD_HOME"] = os.path.join(tempfile.gettempdir(), "no-dashboard-records")
