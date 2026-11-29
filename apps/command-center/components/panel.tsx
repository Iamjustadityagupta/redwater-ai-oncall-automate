export function Panel({title,data}:{title:string,data:unknown}){return <section><h2>{title}</h2>{data==null?<p>No evidence collected yet.</p>:<pre>{JSON.stringify(data,null,2)}</pre>}</section>}
