#!/bin/sh
set -eu
mkdir -p .private
if [ ! -f .private/ecj.jar ]; then
 url=https://repo.maven.apache.org/maven2/org/eclipse/jdt/ecj/3.39.0/ecj-3.39.0.jar
 curl -fsSL "$url" -o .private/ecj.part
 echo "$(curl -fsSL "$url.sha1")  .private/ecj.part" | shasum -a 1 -c -
 mv .private/ecj.part .private/ecj.jar
fi
docker compose cp .private/ecj.jar jobmanager:/tmp/ecj.jar
docker compose exec -T jobmanager sh /code/build.sh
dir=$(mktemp -d)
docker compose cp jobmanager:/tmp/bankclasses "$dir"
(cd "$dir/bankclasses" && zip -q "$dir/league.jar" *.class)
docker compose cp "$dir/league.jar" jobmanager:/tmp/league.jar
