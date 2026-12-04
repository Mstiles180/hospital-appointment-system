
#!/bin/bash

set -e

echo "=================================="
echo "Hospital System Setup"
echo "=================================="

PROJECT="$HOME/projects/hospital-appointment-system"

mkdir -p "$PROJECT"/{app,docker,kubernetes,scripts,screenshots,evidence}

echo "Project directories verified."

echo "Linux user: $(whoami)"
echo "Hostname: $(hostname)"

echo "Project location: $PROJECT"

echo "Setup completed successfully."
