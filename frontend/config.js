// Where the backend lives.
//  - Default: the same server that served this page (run the backend and open http://localhost:8000).
//  - Page opened on the old dev server (port 5500): talks to http://localhost:8000.
//  - Add ?api=http://some-host:8000 to the page address to point somewhere else.
//  - Add ?demo to run on built-in sample data with no backend.
const _q=new URLSearchParams(location.search);
const API_URL=_q.has("demo")?"":(_q.get("api")||(location.protocol==="file:"||location.port==="5500"?"http://localhost:8000":location.origin));
