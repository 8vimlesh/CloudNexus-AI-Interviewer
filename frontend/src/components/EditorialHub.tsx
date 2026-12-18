import { motion, useReducedMotion } from "framer-motion";
import { Link } from "react-router-dom";
import { ArrowUpRight, AudioLines, CalendarDays, FileText } from "lucide-react";
import { useEffect, useState } from "react";

const modules = [
  { to: "/interviews", title: "A conversation, elevated.", text: "Structured voice interviews", Icon: AudioLines },
  { to: "/interviews", title: "Make room for talent.", text: "Scheduling & invitations", Icon: CalendarDays },
  { to: "/interviews", title: "Evidence. Then insight.", text: "Completed interviews & reports", Icon: FileText },
];

export default function EditorialHub({ onEnter }: { onEnter?: () => void }) {
  const reduced = useReducedMotion();
  const [compact, setCompact] = useState(() => window.matchMedia("(max-width: 900px)").matches);
  useEffect(() => {
    const query = window.matchMedia("(max-width: 900px)");
    const update = () => setCompact(query.matches);
    query.addEventListener("change", update);
    return () => query.removeEventListener("change", update);
  }, []);
  const still = reduced || compact;
  return <div className="editorial-home">
    <section className="editorial-hero" aria-labelledby="editorial-title">
      <motion.div initial={reduced ? false : { opacity: 0, y: 18 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: .8 }}>
        <p className="editorial-eyebrow">CLOUDNEXUS / THE HUMAN SIDE OF INTELLIGENCE</p>
        <h1 id="editorial-title">Better conversations.<br /><em>Brighter possibilities.</em></h1>
        <p className="editorial-intro">A thoughtful space for interviews, insight, and the people<br className="desktop-break" /> behind every résumé.</p>
        <div className="editorial-actions"><motion.div whileHover={reduced ? {} : { y: -3, x: 2 }}><button onClick={onEnter} className="editorial-primary">Enter your workspace <ArrowUpRight size={17} /></button></motion.div><a href="#the-process" className="editorial-secondary">▷ Explore the experience</a></div>
      </motion.div>
      <div className="editorial-composition">
        <svg className="editorial-connectors" viewBox="0 0 1000 360" fill="none" aria-hidden="true"><path d="M100 190 Q260 30 500 180 T900 160 M200 300 Q500 50 810 290" stroke="#aaa79e" strokeDasharray="3 7" /></svg>
        <motion.div className="editorial-art" initial={reduced ? false : { opacity: 0 }} animate={{ opacity: 1, y: still ? 0 : [0, -4, 0] }} transition={{ opacity: { duration: .7 }, y: { duration: 7, repeat: Infinity } }}>
          <svg viewBox="0 0 320 350" role="img" aria-label="Monochrome illustration of an interviewer listening attentively">
            <defs><linearGradient id="portrait-shade" x2="1" y2="1"><stop stopColor="#e8e5df"/><stop offset="1" stopColor="#8f918b"/></linearGradient></defs>
            <ellipse cx="160" cy="185" rx="142" ry="160" fill="#e7e5de"/><path d="M45 350 Q35 245 124 235 L196 235 Q285 245 275 350" fill="#292d2b"/><path d="M130 210 L125 250 L160 284 L195 250 L190 210" fill="#b9bbb5"/><path d="M92 115 Q89 40 163 43 Q235 43 228 124 L220 182 Q204 231 160 237 Q112 225 100 184Z" fill="url(#portrait-shade)"/><path d="M91 131 Q60 70 119 32 Q182 -1 223 48 Q250 74 228 135 L214 94 Q162 101 126 65 Q125 109 91 131" fill="#393e39"/><path d="M113 140 Q127 131 141 140 M180 140 Q195 131 209 140" stroke="#53574f" strokeWidth="4" fill="none"/><path d="M159 145 L151 176 L169 177 M138 196 Q161 207 184 194" fill="none" stroke="#787d73" strokeWidth="3"/><path d="M125 249 L106 274 L149 329 L160 284 L173 329 L215 274 L195 249" fill="#f4f1e9"/><path d="M53 340 Q78 293 108 292 M266 340 Q243 293 214 292" stroke="#565d55" fill="none"/></svg>
          <p>THE INTERVIEW, REIMAGINED</p>
        </motion.div>
        {modules.map(({ to, title, text, Icon }, i) => <motion.div key={title} className={`editorial-float float-${i}`} initial={reduced ? false : { opacity: 0 }} animate={{ opacity: 1, y: still ? 0 : [0, -4, 0] }} transition={{ opacity: { duration: .5, delay: reduced ? 0 : i * .1 }, y: { duration: 6 + i, repeat: Infinity } }}><Link to={to}><Icon size={19} /><strong>{title}</strong><p>{text}</p><ArrowUpRight className="float-arrow" size={15}/></Link></motion.div>)}
      </div>
      <div className="editorial-caption"><p>01 / Built around people.</p><a href="#the-process" aria-label="Explore the process">↓</a><p>Less administration. More connection. ✦</p></div>
    </section>
    <motion.section id="the-process" className="editorial-process" initial={reduced ? false : { opacity: 0, y: 25 }} whileInView={{ opacity: 1, y: 0 }} viewport={{ once: true }} transition={{ duration: .7 }}>
      <small>A CLEARER PATH FROM HELLO TO INSIGHT</small><h2>Let the conversation<br /><i>do the meaningful work.</i></h2>
      {modules.map(({ to, title, text }, i) => <Link to={to} key={title} className="editorial-row"><span>0{i + 1}</span><h3>{title}</h3><p>{text}</p><ArrowUpRight size={20}/></Link>)}
    </motion.section>
  </div>;
}
