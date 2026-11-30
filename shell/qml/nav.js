// Spatial focus: pick the neighbour of the current item in the direction of an arrow key.
.pragma library

function collect(item, out, group) {
    var kids = item.children
    for (var i = 0; i < kids.length; ++i) {
        var c = kids[i]
        if (!c || !c.visible || c.opacity === 0)
            continue
        var g = c.navFallback === true ? c : group
        if (c.tvFocusable === true) {
            if (c.navEnabled)
                out.push({ item: c, group: g })
        } else {
            collect(c, out, g)
        }
    }
    return out
}

function rect(entry, root) {
    var p = entry.item.mapToItem(root, 0, 0)
    entry.x = p.x
    entry.y = p.y
    entry.w = entry.item.width
    entry.h = entry.item.height
    entry.cx = p.x + entry.w / 2
    entry.cy = p.y + entry.h / 2
    return entry
}

function best(list, score) {
    var found = null, low = Infinity
    for (var i = 0; i < list.length; ++i) {
        var s = score(list[i])
        if (s < low) {
            low = s
            found = list[i]
        }
    }
    return found
}

function gapX(a, b) { return Math.max(0, Math.max(a.x, b.x) - Math.min(a.x + a.w, b.x + b.w)) }

function horizontal(all, cur, sign) {
    var ahead = all.filter(function (b) { return b !== cur && (b.cx - cur.cx) * sign > 1 })
    function level(b) {
        return Math.min(cur.y + cur.h, b.y + b.h) - Math.max(cur.y, b.y) > 0.3 * Math.min(cur.h, b.h)
    }
    function distance(b) { return Math.abs(b.cx - cur.cx) + Math.abs(b.cy - cur.cy) * 2 }
    var same = ahead.filter(function (b) { return b.group === cur.group && level(b) })
    if (same.length)
        return best(same, distance)
    // leaving or entering a side menu
    var other = ahead.filter(function (b) { return b.group !== cur.group })
    if (!other.length)
        return null
    var target = best(other, function (b) { return distance(b) + (level(b) ? 0 : 100000) })
    if (target.group && target.group.navPreferred) {
        for (var i = 0; i < other.length; ++i)
            if (other[i].item === target.group.navPreferred)
                return other[i]
    }
    return target
}

function vertical(all, cur, sign) {
    var ahead = all.filter(function (b) {
        if (b === cur || b.group !== cur.group || (b.cy - cur.cy) * sign <= 0)
            return false
        return sign > 0 ? b.y >= cur.y + cur.h * 0.5 : b.y + b.h <= cur.y + cur.h * 0.5
    })
    if (!ahead.length)
        return null
    function gap(b) { return sign > 0 ? b.y - (cur.y + cur.h) : cur.y - (b.y + b.h) }
    var nearest = best(ahead, gap)
    var limit = gap(nearest) + Math.min(nearest.h, cur.h) * 0.5
    var row = ahead.filter(function (b) { return gap(b) <= limit })
    return best(row, function (b) { return gapX(cur, b) * 4 + Math.abs(b.cx - cur.cx) + Math.max(0, gap(b)) * 0.1 })
}

// dir: "left" | "right" | "up" | "down"
function next(root, current, dir) {
    var all = collect(root, [], null)
    var cur = null
    for (var i = 0; i < all.length; ++i) {
        rect(all[i], root)
        if (all[i].item === current)
            cur = all[i]
    }
    if (!cur)
        return null
    var found = (dir === "left" || dir === "right")
        ? horizontal(all, cur, dir === "right" ? 1 : -1)
        : vertical(all, cur, dir === "down" ? 1 : -1)
    return found ? found.item : null
}

// scroll every enclosing TvFlick so that the item is fully visible
function reveal(item) {
    var p = item.parent
    while (p) {
        if (p.isTvFlick === true)
            p.reveal(item)
        p = p.parent
    }
}
