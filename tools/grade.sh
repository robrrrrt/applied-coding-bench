#!/bin/sh
# Run in a clean, prepared grader. Emit one JSON verdict as the final line.
set -eu
export PATH="$HOME/.acb/venv/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
export DOTNET_CLI_TELEMETRY_OPTOUT=1 DOTNET_NOLOGO=1
cd "$HOME/acb"
if [ -s submission.patch ]; then
    (cd starter && git apply ../submission.patch) || {
        echo '{"passed":false,"reason":"patch did not apply"}'
        exit 1
    }
fi
case "$1" in
    video-limit)
        (cd starter && python -m unittest discover -s tests)
        exec python grader/grade.py starter ;;
    percentile-accounting|frame-attribution|death-window)
        exec python3 grader/grade.py starter ;;
    darwin-usage)
        # The versioned grader retains smoke failures and runs safe checks independently.
        exec python grader/grade.py starter ;;
    linux-usage)
        # Preserve the smoke outcome without suppressing independent checks.
        smoke_status=0
        dotnet run --project starter/Usage.csproj || smoke_status=$?
        cc -O2 -Wall -Werror -shared -fPIC grader/oracle.c -o grader/liboracle.so
        export LD_LIBRARY_PATH="$PWD/grader"
        exec dotnet run --project grader/Grade.csproj -- "$smoke_status" ;;
    *) exec python3 grader/grade.py starter ;;
esac
