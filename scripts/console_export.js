/* Openagrar DOI export - run in the browser console of an openagrar.de tab
 * that has passed the security check. Downloads CSV files to the download
 * folder and prints numFound for each list in the console.
 */
(async () => {
  const SOLR = "https://www.openagrar.de/servlets/solr/select";
  const ROWS = 200;

  async function fetchAll(q) {
    const dois = new Map();
    let start = 0;
    let found = 0;
    for (;;) {
      const url = new URL(SOLR);
      url.searchParams.set("core", "main");
      url.searchParams.set("q", q);
      url.searchParams.set("rows", String(ROWS));
      url.searchParams.set("start", String(start));
      url.searchParams.set("fl", "id,mods.identifier");
      url.searchParams.set("wt", "json");
      const resp = await fetch(url, { credentials: "include" });
      if (!resp.ok) throw new Error(`HTTP ${resp.status} at start=${start}`);
      const body = await resp.json();
      if (!body.response) {
        throw new Error("unexpected response - pass the security check in this tab first");
      }
      found = body.response.numFound;
      const batch = body.response.docs;
      if (!batch.length) break;
      for (const doc of batch) {
        let ids = doc["mods.identifier"];
        if (typeof ids === "string") ids = [ids];
        for (const id of ids || []) {
          if (typeof id === "string" && id.startsWith("10.")) {
            dois.set(id, doc.id || "");
          }
        }
      }
      if (start + batch.length >= found) break;
      start += ROWS;
    }
    const rows = [...dois.entries()].sort((a, b) => (a[0] < b[0] ? -1 : 1));
    return { found, rows };
  }

  function download(name, rows) {
    const csv = "doi,openagrar_id\n" + rows.map((r) => r.join(",")).join("\n") + "\n";
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
    a.download = name;
    document.body.appendChild(a);
    a.click();
    a.remove();
  }

  const openagrar = await fetchAll(
    'category.top:"mir_genres:research_data" AND objectType:mods AND category.top:"state:published"'
  );
  console.log("openagrar numFound:", openagrar.found, "unique DOIs:", openagrar.rows.length);
  download("openagrar_dois_current.csv", openagrar.rows);

  let thuenen = await fetchAll(
    '+objectType:"mods" +(state:"published" createdby:"guest") +category:"mir_institutes:ti"'
  );
  if (!thuenen.rows.length) {
    console.log("thuenen legacy query found nothing - falling back to broader query");
    thuenen = await fetchAll('objectType:mods AND category:"mir_institutes:ti"');
    download("thuenen_dois_current_broader.csv", thuenen.rows);
  } else {
    download("thuenen_dois_current.csv", thuenen.rows);
  }
  console.log("thuenen numFound:", thuenen.found, "unique DOIs:", thuenen.rows.length);
  console.log("Done - check the download folder.");
})().catch((e) => console.error("EXPORT FAILED:", e.message));
