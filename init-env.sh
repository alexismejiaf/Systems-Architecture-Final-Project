#!/bin/sh
set -euC
umask 077
while IFS= read -r line; do
  case "$line" in
    *=) line="$line$(openssl rand -hex 32)" ;;
  esac
  printf '%s\n' "$line"
done < .env.example > .env
