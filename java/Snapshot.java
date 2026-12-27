import org.apache.flink.table.api.*;
import java.nio.file.*;
/** Bounded handoff. One immutable table per certified input topic. */
public class Snapshot {
 public static void main(String[] a)throws Exception{
  String name=a[0];
  if(!name.matches("(b4|central)_[a-z0-9]{8,24}"))throw new IllegalArgumentException("Invalid batch");
  var t=TableEnvironment.create(EnvironmentSettings.newInstance().inBatchMode().build());
  t.getConfig().getConfiguration().setString("parallelism.default","1");
  t.executeSql(Files.readString(Path.of("/runtime/catalog")));
  t.executeSql("CREATE TEMPORARY TABLE inbox (k STRING,body STRING) WITH ('connector'='kafka','topic'='"+name+"','properties.bootstrap.servers'='kafka:9092','scan.startup.mode'='earliest-offset','scan.bounded.mode'='latest-offset','key.format'='raw','key.fields'='k','value.format'='raw','value.fields-include'='EXCEPT_KEY')");
  t.executeSql("CREATE TABLE lake.bank."+name+" (payload STRING) WITH ('format-version'='2')");
  t.executeSql("INSERT INTO lake.bank."+name+" SELECT MIN(body) FROM inbox WHERE k=JSON_VALUE(body,'$.event_id') AND JSON_VALUE(body,'$.kind') IS NOT NULL GROUP BY k HAVING COUNT(DISTINCT body)=1").await();
 }
}
