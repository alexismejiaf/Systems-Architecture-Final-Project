const audit = db.getSiblingDB("audit");
audit.createCollection("events");
audit.createRole({role:"logger", privileges:[
  {resource:{db:"audit",collection:"events"},actions:["insert","find"]}
], roles:[]});
audit.createUser({user:"billing",pwd:process.env.NOSQL_PASSWORD,roles:["logger"]});
