const p = [{$match: {"restaurant.city": "Vienna", status: {$in: ["placed","confirmed","preparing","picked_up","delivered"]}}}, {$unwind: "$items"},
  {$group: {_id: "$restaurant.id", revenue: {$sum: {$multiply: ["$items.quantity", "$items.unit_price"]}}}}];
function show(label) {
  const r = db.orders.explain("executionStats").aggregate(p);
  const c = r.stages ? r.stages[0].$cursor : r;
  print(label, "returned:", c.executionStats.nReturned, "docsExamined:", c.executionStats.totalDocsExamined, "keysExamined:", c.executionStats.totalKeysExamined);
  print(JSON.stringify(c.queryPlanner.winningPlan));
}
try { db.orders.dropIndex("restaurant.city_1_status_1"); } catch (e) {}
show("WITHOUT index");
db.orders.createIndex({"restaurant.city": 1, status: 1});
show("WITH index");
