#!/usr/bin/env bash
# Proves the ArchUnit rules on sample-project.txt: each must catch the bad code and pass the good code.
# Usage: check-sample.sh CLASSPATH   (archunit and slf4j-api jars)
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
awk -v d="$work/src/" '/^\/\/\/\/ /{if(f)close(f); f=d $2; p=f; sub(/\/[^\/]*$/,"",p); system("mkdir -p " p); next} f{print > f}' "$here/sample-project.txt"
find "$work/src" -name '*.java' -print0 | xargs -0 javac -d "$work/classes"
java -cp "$1" "$here/GuardrailProbe.java" "$here/sample-profile.properties" "$work/classes" 2>/dev/null | tee "$here/sample-output.txt" |
  awk '/^[A-Z]/{n++} /cycles=/{split($2,c,"="); if(c[2]<1){print "NOT PROVEN " $0; b++} next}
       /SKIPPED/{print "NOT PROVEN " $0; b++; next}
       /selected/{ if($4<1 || $4>=$2){print "NOT PROVEN " $0; b++} }
       END{print n+0 " rules, " b+0 " not proven"; exit (n==0 || b>0)}'
