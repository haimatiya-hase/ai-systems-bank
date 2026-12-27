module.exports={
 scheduledRefreshTimer:false,
 jwt:{algorithms:['HS256']},
 checkSqlAuth:async(req,u)=>{
  if(u!=='dashboard')throw Error('Access denied')
  return {password:process.env.CUBEJS_SQL_PASSWORD,superuser:false,securityContext:{role:'dashboard'}}
 },
 contextToGroups:({securityContext:c})=>[c?.role || 'none']
}
