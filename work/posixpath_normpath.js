module.exports = function normpath(path) {
  if (typeof path !== "string") {
    throw new TypeError("normpath expects a str");
  }
  if (path === "") {
    return ".";
  }
  let initialSlashes = path.startsWith("/") ? 1 : 0;
  if (initialSlashes && path.startsWith("//") && !path.startsWith("///")) {
    initialSlashes = 2;
  }
  const newComps = [];
  for (const comp of path.split("/")) {
    if (comp === "" || comp === ".") {
      continue;
    }
    if (
      comp !== ".." ||
      (!initialSlashes && newComps.length === 0) ||
      (newComps.length > 0 && newComps[newComps.length - 1] === "..")
    ) {
      newComps.push(comp);
    } else if (newComps.length > 0) {
      newComps.pop();
    }
  }
  let out = newComps.join("/");
  if (initialSlashes) {
    out = "/".repeat(initialSlashes) + out;
  }
  return out || ".";
};
