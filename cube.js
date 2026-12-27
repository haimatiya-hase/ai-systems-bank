module.exports={
  scheduledRefreshTimer:false,
  jwt:{algorithms:['HS256']},
  checkSqlAuth:async(req,user)=>{
    if(user!=='superset') throw Error("Unknown SQL principal");
    return {password:process.env.CUBEJS_SQL_PASSWORD,superuser:false,
      securityContext:{sub:'league',role:'league'}};
  },
  contextToGroups:({securityContext:c})=>[c?.role || 'none'],
  queryRewrite:(query,{securityContext:c})=>{
    if(!['league','manager','rep','judge','teacher'].includes(c?.role))throw Error('No access');
    const names=[...(query.dimensions||[]),...(query.measures||[]),...(query.segments||[])];
    if(c.role==='league' && names.some(n=>!n.startsWith('TeamLeague.')))throw Error('Aggregates only');
    return query;
  },
  http:{cors:{origin:false}}
}
