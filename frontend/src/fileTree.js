// Turns a flat list of files into nested folders: { name, path, folders: [], files: [] }.
export function buildTree(files) {
  const root = { name: '', path: '', folders: [], files: [] }
  const byPath = new Map([['', root]])

  function folder(path) {
    if (byPath.has(path)) return byPath.get(path)
    const cut = path.lastIndexOf('/')
    const node = { name: path.slice(cut + 1), path, folders: [], files: [] }
    byPath.set(path, node)
    folder(cut === -1 ? '' : path.slice(0, cut)).folders.push(node)
    return node
  }

  for (const file of files) {
    const cut = file.path.lastIndexOf('/')
    folder(cut === -1 ? '' : file.path.slice(0, cut)).files.push({ ...file, name: file.path.slice(cut + 1) })
  }
  for (const node of byPath.values()) {
    node.folders.sort((a, b) => a.name.localeCompare(b.name))
    node.files.sort((a, b) => a.name.localeCompare(b.name))
  }
  return root
}
