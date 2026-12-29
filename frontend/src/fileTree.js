// Turns a flat list of files into nested folders.
export function buildTree(files) {
  const root = { name: '', path: '', folders: [], files: [] }
  const byPath = new Map([['', root]])

  function folder(path) {
    const known = byPath.get(path)
    if (known) return known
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

// Every folder above a file: 'a/b/c.py' gives 'a' and 'a/b'.
export const foldersOf = (path) =>
  path
    .split('/')
    .slice(0, -1)
    .map((_, index, parts) => parts.slice(0, index + 1).join('/'))
