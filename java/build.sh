set -eu
cd /tmp
mkdir -p bankclasses
lib=$(echo /opt/flink/lib/*.jar|tr ' ' ':')
java -Xmx320m -jar /tmp/ecj.jar -17 -nowarn -cp "$lib" -d bankclasses /code/*.java
