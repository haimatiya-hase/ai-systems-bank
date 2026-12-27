import java.util.*;
import java.time.*;
import java.nio.file.*;
import org.apache.flink.api.common.state.*;
import org.apache.flink.api.common.typeinfo.Types;
import org.apache.flink.api.common.eventtime.WatermarkStrategy;
import org.apache.flink.streaming.api.environment.StreamExecutionEnvironment;
import org.apache.flink.streaming.api.functions.KeyedProcessFunction;
import org.apache.flink.table.api.*;
import org.apache.flink.table.api.bridge.java.StreamTableEnvironment;
import org.apache.flink.types.Row;
import org.apache.flink.util.Collector;
import org.apache.flink.shaded.jackson2.com.fasterxml.jackson.databind.*;
import org.apache.flink.shaded.jackson2.com.fasterxml.jackson.databind.node.ObjectNode;

public class League {
 static final ObjectMapper J=new ObjectMapper();
 static String s(JsonNode x,String k){return x.path(k).asText("");}
 static long ts(JsonNode e){return Instant.parse(s(e,"occurred_at")).toEpochMilli();}
 static void check(boolean ok,String reason){if(!ok)throw new IllegalArgumentException(reason);}
 static int rubric(JsonNode a){
  check(a.isArray()&&a.size()==4,"rubric");int sum=0;
  for(JsonNode l:a)sum+=switch(l.asText()){case "missing"->0;case "partial"->1;case "complete"->2;default->throw new IllegalArgumentException("level");};
  return sum;
 }
 public static class Gate extends KeyedProcessFunction<Integer,Row,Row>{
  String cases;
  transient MapState<String,String> state;
  transient Map<String,JsonNode> roster;
  Gate(String cases){this.cases=cases;}
  public void open(org.apache.flink.configuration.Configuration cfg)throws Exception{
   state=getRuntimeContext().getMapState(new MapStateDescriptor<>("league",String.class,String.class));
   roster=new HashMap<>();
   for(JsonNode c:J.readTree(cases))roster.put(s(c,"team_id")+s(c,"case_id"),c);
  }
  void validate(ObjectNode e,String topic,String key,long watermark)throws Exception{
   String t=s(e,"team_id"),id=s(e,"event_id"),sid=s(e,"service_id"),kind=s(e,"event_type"),status=s(e,"status"),k=t+s(e,"case_id");
   JsonNode a=roster.get(k);
   check(a!=null,"unknown_case");
   for(var it=a.fieldNames();it.hasNext();){String f=it.next();check(a.get(f).equals(e.get(f)),"mismatch_"+f);}
   check(id.matches("[A-Za-z0-9_-]{1,100}")&&sid.matches("[A-Za-z0-9_-]{1,80}")&&e.path("schema_version").asInt()==1&&e.path("event_version").isInt()&&!s(e,"note").isBlank()&&!s(e,"channel").isBlank(),"schema");
   check(key.equals(t+":"+sid),"routing");
   long time=ts(e);Instant.parse(s(e,"ingested_at"));
   String raw=e.toString();
   String old=state.get("event"+id);
   check(old==null,raw.equals(old)?"duplicate":"id_conflict");
   int v=e.path("event_version").asInt();
   ObjectNode x=state.contains(k)?(ObjectNode)J.readTree(state.get(k)):J.createObjectNode();
   check(!x.has("sid")||sid.equals(s(x,"sid")),"second_service");
   check(!state.contains("sid"+sid)||k.equals(state.get("sid"+sid)),"service_reuse");
   String last=s(x,"status");
   if(kind.equals("evaluation")){
    check(topic.equals("evaluations")&&s(e,"actor").equals("judge")&&last.equals("closed"),"evaluation_scope");
    check(s(e,"evaluation_id").equals(t+"-E"+s(e,"case_id").substring(5))&&v==e.path("evaluation_version").asInt()&&v>x.path("ev").asInt(),"evaluation_version");
    check(e.path("closure").asInt()==x.path("closure").asInt(),"closure");
    check(e.path("rating").isInt()&&e.get("rating").asInt()>=1&&e.get("rating").asInt()<=5,"rating");
    check(Set.of("draft","approved","revoked").contains(status)&&(status.equals("draft")?e.path("approver").isNull():s(e,"approver").equals("judge")),"approval");
    check(!status.equals("revoked")||x.path("active").asBoolean(),"no_active");
    e.put("q_units",rubric(e.get("q"))).put("d_units",rubric(e.get("d")));
    x.put("ev",v);if(!status.equals("draft"))x.put("active",status.equals("approved"));
   }else{
    check(topic.equals("services")&&s(e,"actor").equals(s(a,"representative_id")),"owner");
    check(v==x.path("v").asInt()+1,"old_or_gap");
    check(time>=x.path("time").asLong(),"negative_time");
    String next=switch(kind){
     case "service_opened"->{check(last.isEmpty(),"already_open");x.put("start",time);yield "open";}
     case "first_response"->{check(last.equals("open"),"response");x.put("delay_ms",time-x.get("start").asLong());yield "in_progress";}
     case "resolved"->{check(last.equals("in_progress"),"resolve");yield "resolved";}
     case "closed"->{check(last.equals("resolved"),"close");x.put("closure",v);yield "closed";}
     case "reopened"->{check(last.equals("closed"),"reopen");x.put("closure",0).put("active",false);yield "in_progress";}
     case "note"->{check(!last.isEmpty(),"missing");yield last;}
     default->throw new IllegalArgumentException("type");};
    check(status.equals(next),"transition");
    x.put("sid",sid).put("v",v).put("status",status).put("time",time);
    e.put("delay_ms",x.path("delay_ms").asLong(-1)).put("closure",x.path("closure").asInt());
   }
   e.put("late",time<watermark);
   state.put("event"+id,raw);state.put("sid"+sid,k);state.put(k,x.toString());
  }
  public void processElement(Row r,Context ctx,Collector<Row> out)throws Exception{
   String raw=(String)r.getField(1),reason="ok",payload=null;
   try{
    ObjectNode e=(ObjectNode)J.readTree(raw);
    validate(e,(String)r.getField(2),(String)r.getField(0),ctx.timerService().currentWatermark());
    payload=e.toString();
   }catch(IllegalArgumentException ex){reason=ex.getMessage();}
    catch(org.apache.flink.shaded.jackson2.com.fasterxml.jackson.core.JsonProcessingException|ClassCastException|NullPointerException|DateTimeException ex){reason="malformed";}
   out.collect(Row.of(raw,reason,payload));
  }
 }
 public static void main(String[] args)throws Exception{
  String cases=Files.readString(Path.of("/runtime/cases"));
  var env=StreamExecutionEnvironment.getExecutionEnvironment();
  env.setParallelism(1);env.enableCheckpointing(12000);
  env.getCheckpointConfig().setMinPauseBetweenCheckpoints(4000);
  var tab=StreamTableEnvironment.create(env);
  tab.executeSql(Files.readString(Path.of("/runtime/catalog")));
  tab.executeSql("CREATE DATABASE IF NOT EXISTS lake.bank");
  String opt=" WITH ('format-version'='2','write.distribution-mode'='none','write.parquet.compression-codec'='snappy')";
  tab.executeSql("CREATE TABLE IF NOT EXISTS lake.bank.audit (raw_data STRING, reason STRING)"+opt);
  for(String name:List.of("service_log","assessments","allocation"))tab.executeSql("CREATE TABLE IF NOT EXISTS lake.bank."+name+" (payload STRING)"+opt);
  if(args.length>0&&args[0].equals("seed")){
   List<String> rows=new ArrayList<>();
   for(JsonNode n:J.readTree(cases))rows.add("('"+n.toString()+"')");
   tab.executeSql("INSERT INTO lake.bank.allocation VALUES "+String.join(",",rows)).await();return;
  }
  tab.executeSql("CREATE TEMPORARY TABLE incoming (routing STRING, body STRING, src STRING METADATA FROM 'topic' VIRTUAL) WITH ('connector'='kafka','topic'='services;evaluations','properties.bootstrap.servers'='kafka:9092','properties.group.id'='bank3','scan.startup.mode'='earliest-offset','key.format'='raw','key.fields'='routing','value.format'='raw','value.fields-include'='EXCEPT_KEY')");
  tab.executeSql("CREATE TEMPORARY TABLE errors (body STRING) WITH ('connector'='kafka','topic'='rejected','properties.bootstrap.servers'='kafka:9092','format'='raw')");
  var ds=tab.toDataStream(tab.from("incoming")).assignTimestampsAndWatermarks(WatermarkStrategy.<Row>forBoundedOutOfOrderness(Duration.ofMinutes(5)).withTimestampAssigner((r,t)->{try{return ts(J.readTree((String)r.getField(1)));}catch(Exception e){return 0L;}}));
  var gate=ds.keyBy(r->0).process(new Gate(cases)).returns(Types.ROW_NAMED(new String[]{"raw_data","reason","payload"},Types.STRING,Types.STRING,Types.STRING)).uid("league-gate");
  tab.createTemporaryView("validated",tab.fromDataStream(gate));
  var set=tab.createStatementSet();
  set.addInsertSql("INSERT INTO lake.bank.audit SELECT raw_data,reason FROM validated");
  set.addInsertSql("INSERT INTO lake.bank.service_log SELECT payload FROM validated WHERE reason='ok' AND JSON_VALUE(payload,'$.event_type') <> 'evaluation'");
  set.addInsertSql("INSERT INTO lake.bank.assessments SELECT payload FROM validated WHERE reason='ok' AND JSON_VALUE(payload,'$.event_type') = 'evaluation'");
  set.addInsertSql("INSERT INTO errors SELECT JSON_OBJECT('reason' VALUE reason,'input' VALUE raw_data) FROM validated WHERE reason<>'ok'");
  set.execute();
 }
}
