// Footnote label formatter — a, b, c... per page
#let fnLabel(n) = numbering("a", n)

#let emitPageXrefs(page) = context {
  let seen-pages = state("bg-xref-note-pages", ()).get()
  let page-xrefs = query(selector(<bg-xref>))
    .filter(xref => xref.location().page() == page)
  if page-xrefs.len() > 0 and not page in seen-pages {
    state("bg-xref-note-pages", ()).update(old => old + (page,))
    footnote(numbering: _ => [])[
      #context {
        let page-xrefs = query(selector(<bg-xref>))
          .filter(xref => xref.location().page() == here().page())
        if page-xrefs.len() > 0 [
          #set par(first-line-indent: 0pt, justify: false, leading: 0.35em)
          #v(0.55em)
          #for i in range(page-xrefs.len()) [
            #if i > 0 { h(-0.2em); ", " }
            #page-xrefs.at(i).value.body
          ]
        ]
      }
    ]
  }
}

// Native note helpers. Footnotes use visible alphabetical callouts. Templates can
// set bg-note-mode to "footer" to collect notes into a shared page footer, or
// "native-xref-footnote" to place cross-references as markerless native notes.
#let noteFn(body) = {
  counter("bg-fn").step()
  context {
    let n = counter("bg-fn").get().first()
    let mode = state("bg-note-mode", "native").get()
    if mode == "footer" {
      super(text(fill: maroon, size: 0.65em)[#fnLabel(n)])
      state("bg-fn-items", ()).update(old => old + ((n, body),))
    } else {
      if mode == "native-xref-footnote" {
        [#metadata((id: n)) <bg-normal-fn>]
      }
      footnote(numbering: _ => fnLabel(n))[#body]
      if mode == "native-xref-footnote" {
        context {
          let page = here().page()
          let page-notes = query(selector(<bg-normal-fn>))
            .filter(note => note.location().page() == page)
          if page-notes.len() > 0 and page-notes.last().value.id == n {
            emitPageXrefs(page)
          }
        }
      }
    }
  }
}
#let crossrefFn(body) = {
  context {
    let mode = state("bg-note-mode", "native").get()
    if mode == "footer" {
      state("bg-xref-items", ()).update(old => old + (body,))
    } else if mode == "native-xref-footnote" {
      [#metadata((body: body)) <bg-xref>]
      context {
        let page = here().page()
        let page-notes = query(selector(<bg-normal-fn>))
          .filter(note => note.location().page() == page)
        if page-notes.len() == 0 {
          emitPageXrefs(page)
        }
      }
    } else {
      state("bg-xref-items", ()).update(old => old + (body,))
    }
  }
}

#let c(num) = {
  // Store chapter number in state so verse 1 can access it
  state("current-chapter", 1).update(num)
}
#let v(num) = {
  let n = repr(num).replace("[", "").replace("]", "").trim()
  if n == "1" {
    context {
      let ch = state("current-chapter", 1).get()
      text(fill: maroon, weight: "bold", size: 2em)[#ch]
    }
  } else {
    super(text(fill: maroon, size: 1em)[#num])
  }
}



#let va(num) = {text(style:"italic")[\(#num\)]}

#let ca(num) = {text(style:"italic")[\(#num\)]}

#let cd(term) = {
  align(left)[
    #par(first-line-indent: 1.5em,
      hanging-indent: 0.5em,
      justify:false)[
        #text(style:"italic")[#term]
      ]
    ]
}

#let d(term) = {
  align(left)[
    #par(first-line-indent: 1.5em,
      hanging-indent: 0.5em,
      justify:false)[
        #text(style:"italic")[#term]
      ]
    ]
}

#let s(num,term) = {
  heading(level:num+1)[#text(size: 1em)[#term]]
}

#let sr(term) = {
  align(left)[
    #par(first-line-indent: 0em,
      hanging-indent: 0em,
      justify: false)[
        #text(style:"italic")[#term]
      ]
    ]
}

#let r(term) = {
  align(left)[
    #par(first-line-indent: 0em,
      hanging-indent: 0em,
      justify: false)[
        #text(style:"italic")[#term]
      ]
    ]
}

#let ms(num,term) = {align(center,
                       heading(level:num)[#text(size: 1em)[#upper[#term]]])}

#let mr(term) = {
  align(center)[
    #par(first-line-indent: 0em,
      hanging-indent: 0em,
      justify: false)[
        #text(style:"italic")[#term]
      ]
    ]
}

#let sp(term) = {
  align(left)[
    #par(first-line-indent: 0em,
      hanging-indent: 0.5em,
      justify:false)[
        #text(style:"italic")[#term]
      ]
    ]
}

#let sd(num) = {
  for value in range(num) {
    linebreak()
  
  }
}

#let p(term) = {
  align(left)[
    #par(first-line-indent: 1em,
      hanging-indent: 0em,
      justify: true)[
        #text(style:"normal")[#term]
      ]
    ]
}

#let m(term) = {
  align(left)[
    #par(first-line-indent: 0em,
      hanging-indent: 0em,
      justify: true)[
        #text(style:"normal")[#term]
      ]
    ]
}
#let po(term) = {
  align(left)[
    #par(first-line-indent: 0em,
      hanging-indent: 0em,
      justify: true)[
        #text(style:"normal")[#term]
      ]
    ]
}

#let cls(term) = {
  align(right)[
    #par(first-line-indent: 0em,
      hanging-indent: 0em,
      justify: true)[
        #text(style:"normal")[#term]
      ]
    ]
}

#let pr(term) = {
  align(right)[
    #par(first-line-indent: 0em,
      hanging-indent: 0em,
      justify: false)[
        #text(style:"normal")[#term]
      ]
    ]
}

#let pc(term) = {
  align(center)[
    #par(first-line-indent: 0em,
      hanging-indent: 0em,
      justify: false)[
        #text(style:"normal")[#term]
      ]
    ]
}

#let pm(term) = {
  align(left)[
    #par(first-line-indent: 1.5em,
      hanging-indent: 0.5em,
      justify: true)[
        #text(style:"normal")[#term]
      ]
    ]
}

#let pmo(term) = {
  align(left)[
    #par(first-line-indent: 0.5em,
      hanging-indent: 0.5em,
      justify: true)[
        #text(style:"normal")[#term]
      ]
    ]
}

#let pmc(term) = {
  align(left)[
    #par(first-line-indent: 0.5em,
      hanging-indent: 0.5em,
      justify: true)[
        #text(style:"normal")[#term]
      ]
    ]
}

#let pmr(term) = {
  align(left)[
    #par(first-line-indent: 1em,
      hanging-indent: 0em,
      justify: true)[
        #text(style:"normal")[#term]
      ]
    ]
}

#let pi(ind, term) = {
  align(left)[
    #par(first-line-indent: ind+1em,
      hanging-indent: ind,
      justify: true)[
        #text(style:"normal")[#term]
      ]
    ]
}

#let mi(ind, term) = {
  align(left)[
    #par(first-line-indent: ind,
      hanging-indent: ind,
      justify: true)[
        #text(style:"normal")[#term]
      ]
    ]
}

#let lit(term) = {
  align(right)[
        #text(style:"italic")[#term]
    ]
}

#let nb(term) = {
  align(left)[
    #par(first-line-indent: 1em,
      hanging-indent: 0em,
      justify: true)[
        #text(style:"normal")[#term]
      ]
    ]
}

#let ph(ind, term) = {
  align(left)[
    #par(first-line-indent: 0em,
      hanging-indent: ind,
      justify: true)[
        #text(style:"normal")[#term]
      ]
    ]
}

#let q(ind, term) = {
  align(left)[
    #par(first-line-indent: ind,
      hanging-indent: ind+2em,
      justify: false,
      leading: 0.45em,
      spacing: 0.6em)[
        #text(style:"normal")[#term]
      ]
    ]
}

#let qr(term) = {
  align(right)[
    #par(first-line-indent: 0.5em,
      hanging-indent: 2.5em,
      justify: false,
      leading: 0.45em,
      spacing: 0.6em)[
        #text(style:"normal")[#term]
      ]
    ]
}

#let qc(term) = {
  align(center)[
    #par(first-line-indent: 0.5em,
      hanging-indent: 2.5em,
      justify: false,
      leading: 0.45em,
      spacing: 0.6em)[
        #text(style:"normal")[#term]
      ]
    ]
}

#let qa(term) = {
  align(center)[
    #par(first-line-indent: 0.5em,
      hanging-indent: 2.5em,
      justify: false,
      leading: 0.45em,
      spacing: 0.6em)[
        #text(style:"italic")[#term]
      ]
    ]
}

#let qm(ind, term) = {
  align(left)[
    #par(first-line-indent: ind,
      hanging-indent: ind+2em,
      justify: false,
      leading: 0.45em,
      spacing: 0.6em)[
        #text(style:"italic")[#term]
      ]
    ]
}

#let qd(term) = {
  align(left)[
    #par(first-line-indent: 0em,
      hanging-indent: 0em,
      justify: true,
      leading: 0.45em,
      spacing: 0.6em)[
        #text(style:"italic")[#term]
      ]
    ]
}

#let mt(num, term) = {heading(level:num)[#text(size: 1em)[#term]]}

#let mte(num, term) = {heading(level: num+1)[#text(size: 1em)[#term]]}



#let toc(term) = { 
  show heading: none
  [
  #heading(level: 1)[#text(size: 1em)[#term]] <book>
  ]
}

#let imt(num, term) = {align(center, heading(level:num+1)[#text(size: 1em)[#term]])}

#let is(num, term) = {align(center,heading(level:num+2)[#text(size: 1em)[#term]])}

#let ip(term) = {
  align(left)[
    #par(first-line-indent: 1em,
      hanging-indent: 0em,
      justify: true)[
        #text(style:"normal")[#term]
      ]
    ]
}

#let ipi(term) = {
  align(left)[
    #par(first-line-indent: 2em,
      hanging-indent: 1em,
      justify: true)[
        #text(style:"normal")[#term]
      ]
    ]
}

#let im(term) = {
  align(left)[
    #par(first-line-indent: 0em,
      hanging-indent: 0em,
      justify: true)[
        #text(style:"normal")[#term]
      ]
    ]
}

#let imi(term) ={
  align(left)[
    #par(first-line-indent: 1em,
      hanging-indent: 1em,
      justify: true)[
        #text(style:"normal")[#term]
      ]
    ]
}

#let ipq(term)  = {
  align(left)[
    #par(first-line-indent: 2em,
      hanging-indent: 1em,
      justify: true)[
        #text(style:"italic")[#term]
      ]
    ]
}

#let imq(term) = {
  align(left)[
    #par(first-line-indent: 1em,
      hanging-indent: 1em,
      justify: true)[
        #text(style:"italic")[#term]
      ]
    ]
}

#let ipr(term) = {
  align(right)[
    #par(first-line-indent: 1em,
      hanging-indent: 0em,
      justify: true)[
        #text(style:"normal")[#term]
      ]
    ]
}

#let ipc(term) = {
  align(center)[
    #par(first-line-indent: 1em,
      hanging-indent: 0em,
      justify: true)[
        #text(style:"normal")[#term]
      ]
    ]
}

#let iq(ind, term) = {
  align(left)[
    #par(first-line-indent: ind,
      hanging-indent: ind+2em,
      justify: false,
      leading: 0.45em,
      spacing: 0.6em)[
        #text(style:"normal")[#term]
      ]
    ]
}

#let ili(ind, term) = {
  align(left)[
    #par(first-line-indent: ind,
      hanging-indent: calc.abs(ind + 0.5em),
      justify: true,
      leading: 0.45em,
      spacing: 0.6em)[
        #text(style:"normal")[#term]
      ]
    ]
}

#let ib = {
  linebreak()
  linebreak()
}

#let iot(term) = {heading(level:2)[#text(size: 1em)[#term]]}

#let io(ind, term) = {
  align(left)[
    #par(first-line-indent: ind,
      hanging-indent: ind + 0.5em,
      justify: true,
      leading: 0.45em,
      spacing: 0.6em)[
        #text(style:"normal")[#term]
      ]
    ]
}

#let iex(term) = {
  align(left)[
    #par(first-line-indent: 1em,
      hanging-indent: 0em,
      justify: true)[
        #text(style:"normal")[#term]
      ]
    ]
}

#let imte(num, term) = { heading(level: num+2)[#text(size: 1em)[#term]]}

#let ie(term) = {
  align(left)[
    #par(first-line-indent: 1em,
      hanging-indent: 0em,
      justify: true)[
        #text(style:"normal")[#term]
      ]
    ]
}

#let f(term)  = { noteFn(term) }
#let fe(term) = { noteFn(term) }
#let ef(term) = { noteFn(term) }
#let fr(term) = {
  strong([#term])
}
#let ft(term) = {
  term
}
#let fq(term) = {
  emph[#term]
}
#let fqa(term) = {
  emph[#term]
}
#let fk(term) = {
  smallcaps[#term]
}
#let fl(term) = {
  term
}
#let fw(term) = {
  text(tracking:1.5em)[#term]
}
#let fp(term) = {
  parbreak()
  term
}
#let fv(term) = {
  super[#term]
}
#let fdc(term) = {
  term
}
#let fm(term) = {
  [```[``` #term ```]```]
}

#let x(term) = { crossrefFn(term) }

#let ex(term) = { crossrefFn(term) }

#let xo(term) = context {
  strong([#term])
}

#let xop(term) = {
  strong([#term])
}

#let xt(term) = {
    term
}

#let xt-outside(term) = { crossrefFn(term) }

#let xk(term) = {
  smallcaps[#term]
}

#let xq(term) = {
  emph[#term]
}

#let xta(term) = {
  term
}

#let xot(term) = {
  term
}

#let xnt(term) = {
  term
}

#let xdc(term) = {
  term
}

#let add(term) = {
  emph[#term]
}

#let bk(term) = {
  emph[#term]
}

#let dc(term) = {
  term
}

#let em(term) = {
  emph[#term]
}

#let jmp(term) = {
  term
}

#let k(term) = {
  strong[#term]
}

#let nd(term) = {
  smallcaps[#term]
}

#let ord(term) = {
  super[#term]
}

#let pn(term) = {
  term
}

#let png(term) = {
  term
}

#let qt(term) = {
  emph[#term]
}

#let rb(term) = {
  term
}

#let rq(term) = {
  align( right, text(size:1em, style:"italic")[#term])
}

#let ref(href,term) = context {
  let href2 = "sid:"+href.replace(regex("\-.*$"),"").replace(" ", "_" )
  let locs = query(selector(label(href2)))
  if locs.len()>0 {
    link(label(href2))[#term]
  } else {
    term
  }
}

#let sig(term) = {
  emph[#term]
}

#let sls(term) = {
  text(style: "italic", weight:"thin" )[#term]
}

#let tl(term) = {
  emph[#term]
}

#let w(term) = {
  term
}
#let wa(term) = {
  term
}
#let wg(term) = {
  term
}
#let wh(term) = {
  term
}

#let wj(term) = {
  text(fill: maroon)[#term]
}

#let addpn(term) = {
  term
}

#let pro(term) = {
  term
}

#let bd(term) = {
  strong[#term]
}

#let it(term) = {
  emph[#term]
}

#let bdit(term) = {
  strong[#emph[#term]]
}

#let no(term) = {
  text(style: "normal", weight:"regular", fill:black, tracking:0pt)
}

#let sc(term) = {
  smallcaps[#term]
}

#let sup(term) = {
  super[#term]
}

#let ior(term) = {
  emph[#term]
}

#let iqt(term) = {
  emph[#term]
}

#let qac(term) = {
  strong[#term]
}

#let qs(term) = {
  align(right, emph[#term])
}

#let pb = {
  pagebreak()
}

#let optbreak = {
  linebreak()
}

#let b = {
  linebreak()
}

#let lh(term) = {
  align(left)[
    #par(first-line-indent: 1em,
      hanging-indent: 0em,
      justify: true)[
        #text(style:"normal")[#term]
      ]
    ]
}

#let lf(term) = {
  align(left)[
    #par(first-line-indent: 0em,
      hanging-indent: 0em,
      justify: true)[
        #text(style:"normal")[#term]
      ]
    ]
}

#let li(ind, term) = {
  align(left)[
    #par(first-line-indent: ind,
      hanging-indent: calc.abs(ind + 0.5em),
      justify: true,
      leading: 0.45em,
      spacing: 0.6em)[
        #text(style:"normal")[#term]
      ]
    ]
}

#let lim(ind, term) = {
  align(left)[
    #par(first-line-indent: ind,
      hanging-indent: calc.abs(ind + 0.5em),
      justify: true,
      leading: 0.45em,
      spacing: 0.6em)[
        #text(style:"normal")[#term]
      ]
    ]
}

#let litl(term) = {
  box(width:1fr, repeat([.]))
  term
}

#let lik(term) = {
  box(width: 2cm, [#term])
}

#let liv(num, term) = {
  term
}

#let tr = { linebreak() }

#let th(frac,term) = {
  box(width: frac,[ 
    #align(left, [
      #strong[#term]
    ])
  ])
}

#let thr(frac,term) = {
  box(width: frac,[ 
    #align(right, [
      #strong[#term]
    ])
  ])
}

#let thc(frac,term) = {
  box(width: frac,[ 
    #align(center, [
      #strong[#term]
    ])
  ])
}

#let tc(frac,term) = {
  box(width: frac,[ 
    #align(left, [#term])
  ])
}

#let tcr(frac,term) = {
  box(width: frac,[ 
    #align(right, [#term])
  ])
}

#let tcc(frac,term) = {
  box(width: frac,[ 
    #align(center, [#term])
  ])
}

#let fig(path, scope, ref, alt, loc, copy, caption_str) = {
  let cap = [#caption_str]
  if ref != "-" {
    cap = cap + emph[ (#ref)]
  }
  if copy != "-" {
    cap = cap + emph[ \[#copy\]]
  }
  
  figure(
    image(path, width: auto),
    alt: alt,
    scope: scope,
    caption: cap,
    placement: auto,
    supplement: none,
    gap: 0.65em,
    numbering: none,
    outlined: true
  )
}

#let esb(term) = {
  place(bottom, scope: "parent", float: true)[
    #block(width: 100%, fill: luma(225), inset: 15pt, breakable: true)[#term]
  ]
}
