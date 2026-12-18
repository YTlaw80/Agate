#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p build/check
javac -d build/check src/com/ytlaw80/agate/FirstRun.java check/ConsentTest.java
java -ea -cp build/check com.ytlaw80.agate.ConsentTest
