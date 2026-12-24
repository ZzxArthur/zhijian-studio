import { useRef, useState, type ReactNode } from 'react'
import {
  Forward,
  BatteryFull,
  ChevronLeft,
  ChevronRight,
  Ellipsis,
  Eye,
  Headphones,
  Heart,
  Image as ImageIcon,
  Menu,
  MessageCircle,
  MessageSquare,
  PencilLine,
  Plus,
  Search,
  Share,
  Signal,
  Star,
  ThumbsUp,
  Wifi,
  X,
} from 'lucide-react'
import { WechatArticle, type Theme } from './WechatArticle'
import { CardSample } from './TemplateGallery'
import type { Card } from './PublishTools'
import './phone.css'

type Note = {
  issueId: string
  cards: string[]
  spark?: Card
  index: number
  onIndex: (i: number) => void
  title: string
  body: string
  tags: string[]
  brand: string
  day: string
  comment: string
}

type Article = {
  title: string
  author: string
  brand: string
  summary: string
  original: boolean
  day: string
  body: string
  theme: Theme
  lead: string
  square: string
}

function Phone({
  scenes,
  second,
  change,
  children,
}: {
  scenes: [string, string]
  second: boolean
  change: (second: boolean) => void
  children: ReactNode
}) {
  return (
    <div className="ph-preview">
      <div className="ph-scenes" role="group" aria-label="手机预览场景">
        {scenes.map((name, i) => (
          <button
            key={name}
            type="button"
            aria-pressed={second === Boolean(i)}
            onClick={() => change(Boolean(i))}
          >
            {name}
          </button>
        ))}
      </div>
      <div className="ph-device" role="region" aria-label={scenes[Number(second)] + '模拟预览'}>
        <div className="ph-screen">
          <div className="ph-system" aria-hidden="true">
            <b>9:41</b>
            <i />
            <Signal />
            <Wifi />
            <BatteryFull />
          </div>
          {children}
          <div className="ph-home" />
        </div>
      </div>
    </div>
  )
}

function Avatar({ name }: { name: string }) {
  return (
    <i className="ph-avatar" aria-hidden="true">
      {Array.from(name)[0]}
    </i>
  )
}

function Carousel({ cards, index, onIndex }: Pick<Note, 'cards' | 'index' | 'onIndex'>) {
  const touch = useRef(0)
  if (!cards.length) return <div className="ph-carousel ph-blank">卡片待生成</div>
  const step = (direction: number) => onIndex((index + direction + cards.length) % cards.length)
  return (
    <div
      aria-label="笔记卡片轮播"
      role="group"
      onKeyDown={(e) => {
        if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') {
          e.preventDefault()
          step(e.key === 'ArrowLeft' ? -1 : 1)
        }
      }}
    >
      <div
        className="ph-carousel"
        onPointerDown={(e) => {
          touch.current = e.clientX
          e.currentTarget.setPointerCapture(e.pointerId)
        }}
        onPointerUp={(e) => {
          if (!e.currentTarget.hasPointerCapture(e.pointerId)) return
          const delta = e.clientX - touch.current
          if (Math.abs(delta) > 36) step(delta < 0 ? 1 : -1)
        }}
      >
        <img src={cards[index]} alt={'笔记卡片 ' + (index + 1)} draggable={false} />
        <span aria-live="polite">
          {index + 1}/{cards.length}
        </span>
        {cards.length > 1 && (
          <>
            <button
              type="button"
              aria-label="上一张卡片"
              onPointerDown={(e) => e.stopPropagation()}
              onClick={() => step(-1)}
            >
              <ChevronLeft />
            </button>
            <button
              type="button"
              aria-label="下一张卡片"
              onPointerDown={(e) => e.stopPropagation()}
              onClick={() => step(1)}
            >
              <ChevronRight />
            </button>
          </>
        )}
      </div>
      <div className="ph-dots">
        {cards.map((_, i) => (
          <button
            key={i}
            type="button"
            aria-label={'预览第 ' + (i + 1) + ' 张卡片'}
            aria-pressed={index === i}
            onClick={() => onIndex(i)}
          />
        ))}
      </div>
    </div>
  )
}

function Discovery({
  title,
  brand,
  cover,
  open,
}: {
  title: string
  brand: string
  cover: ReactNode
  open: () => void
}) {
  return (
    <>
      <div className="ph-discovery" aria-hidden="true">
        <Menu />
        <span>关注</span>
        <b>发现</b>
        <span>附近</span>
        <Search />
      </div>
      <div className="ph-scroll ph-feed" aria-label="左上角为本期笔记，其余内容与互动数据为示意">
        <div>
          <button className="ph-tile" type="button" onClick={open} aria-label="打开本期笔记详情">
            {cover}
            <strong>{title}</strong>
            <div>
              <Avatar name={brand} />
              <span>{brand}</span>
              <Heart />赞
            </div>
          </button>
          <article className="ph-tile">
            <div className="ph-writing">
              <b>写作的日常</b>
              <img src="/typewriter.png" alt="" />
            </div>
            <strong>写满十二本手账，我留下的三个习惯</strong>
            <div>
              <Avatar name="纸上行舟" />
              <span>纸上行舟</span>
              <Heart />
              327
            </div>
          </article>
        </div>
        <div>
          <article className="ph-tile">
            <svg viewBox="0 0 300 307" aria-hidden="true">
              <rect width="300" height="307" fill="#7cbdca" />
              <circle cx="210" cy="82" r="53" fill="#ffe4a4" />
              <path d="M0 122L35 100 59 106 106 74 141 130 174 138 300 119V175H0" fill="#508283" />
              <path d="M0 150H300V307H0Z" fill="#215d6d" />
              <path d="M0 171H300V309H0Z" fill="#248f96" />
              <path d="M0 198Q135 142 216 188T300 174V307H0" fill="#8fd3c6" />
              <path d="M0 246Q65 168 166 218T300 226V307H0" fill="#fff6d9" />
              <path d="M0 260Q65 182 166 232T300 244V307H0" fill="#f4ce8d" />
              <path d="M16 231Q119 195 193 246T320 226" stroke="#fff" strokeWidth="3" fill="none" />
              <path d="M151 168h34v-3h-34M240 163h31v-3h-31M112 181h28v-2h-28" fill="#fdf4c8" />
              <path
                d="M48 46q16-5 24 8 7-17 29-15-22 4-28 25-14-16-25-18M119 37q10-5 18 4 6-10 17-10-12 4-17 16-8-9-18-10"
                fill="#2c5660"
              />
              <path d="M215 191l-32-5 32-56z" fill="#fff4d6" />
              <path d="M219 189l21-4-21-42Z" fill="#ff8a56" />
              <path d="M179 189l64 2-7 7h-47z" fill="#203e50" />
              <path d="M117 263q-9-13-5-27l6-6 9 3-2 27" fill="#a3472a" />
              <path d="M119 238l-5 46m9-46 4 40" stroke="#353636" strokeWidth="5" />
              <circle cx="119" cy="226" r="8" fill="#303233" />
            </svg>
            <strong>沿着海岸线，去一个没有闹钟的地方</strong>
            <div>
              <Avatar name="小满的海" />
              <span>小满的海</span>
              <Heart />
              816
            </div>
          </article>
          <article className="ph-tile">
            <svg viewBox="0 0 300 395" aria-hidden="true">
              <rect width="300" height="395" fill="#cf7352" />
              <path d="M0 0H300L114 395H0Z" fill="#eaa665" />
              <path d="M0 171L101 0H64L0 102M19 395L232 0H199L0 367V395" fill="#a75735" opacity=".46" />
              <ellipse cx="175" cy="209" rx="94" ry="89" fill="#944329" opacity=".7" />
              <circle cx="151" cy="186" r="97" fill="#fff2d5" />
              <circle cx="151" cy="186" r="80" fill="#d7c2a5" stroke="#a0775a" strokeWidth="2" />
              <g transform="translate(150 175) rotate(26)">
                <ellipse cx="76" rx="30" ry="18" fill="none" stroke="#fff7dc" strokeWidth="14" />
                <circle r="71" fill="#fff7dc" />
                <circle r="61" fill="#6d361f" />
                <circle r="55" fill="#ae6734" />
                <path d="M-3 38C-104-23-15-60 0-17 29-62 85-5-3 38" fill="#fff6db" />
                <path
                  d="M0 34V-13M-4 17l-22-24M5 13L25-8"
                  stroke="#d29058"
                  strokeWidth="5"
                  strokeLinecap="round"
                />
              </g>
              <path d="M61 349l121-61" stroke="#5a3828" strokeWidth="10" strokeLinecap="round" />
              <ellipse
                cx="194"
                cy="281"
                rx="33"
                ry="19"
                fill="#655140"
                transform="rotate(-26 194 281)"
              />
            </svg>
            <strong>今天这一杯，在家也能做</strong>
            <div>
              <Avatar name="小圆桌" />
              <span>小圆桌</span>
              <Heart />
              562
            </div>
          </article>
        </div>
      </div>
      <div className="ph-tabs" aria-hidden="true">
        <b>首页</b>视频
        <i>
          <Plus />
        </i>
        消息<span>我</span>
      </div>
    </>
  )
}

export function XhsPhone({ issueId, cards, spark, index, onIndex, title, body, tags, brand, day, comment }: Note) {
  const [discover, setDiscover] = useState(false)
  const name = brand || '我的账号'
  const poster = spark && (
    <CardSample
      style="viral_quote"
      issueId={issueId}
      spark={spark}
      fallbackTitle={spark.body.replaceAll('==', '')}
    />
  )
  return (
    <Phone scenes={['笔记详情', '发现页双列']} second={discover} change={setDiscover}>
      {discover ? (
        <Discovery
          cover={poster || (cards[0]
            ? <img src={cards[0]} alt="本期封面" />
            : <span className="ph-blank">封面待生成</span>)}
          brand={name}
          title={title}
          open={() => {
            onIndex(0)
            setDiscover(false)
          }}
        />
      ) : (
        <>
          <div className="ph-account">
            <button type="button" aria-label="返回发现页" onClick={() => setDiscover(true)}>
              <ChevronLeft />
            </button>
            <Avatar name={name} />
            <b>{name}</b>
            <span>关注</span>
            <Share />
          </div>
          <div className="ph-scroll" tabIndex={0} aria-label="笔记内容">
            {poster || <Carousel cards={cards} index={index} onIndex={onIndex} />}
            <div className="ph-note">
              <h3>{title}</h3>
              <p>{body}</p>
              <p className="ph-tags">{tags.filter(Boolean).join(' ')}</p>
              <time>编辑于 {day || '发布当天'}</time>
              {comment && (
                <div className="ph-comment">
                  <b>共 1 条评论</b>
                  <Avatar name={name} />
                  <div>
                    <span>
                      {name} <small>作者</small>
                    </span>
                    <p>{comment}</p>
                  </div>
                  <Heart />
                </div>
              )}
            </div>
          </div>
          <div className="ph-social" aria-hidden="true">
            <span>
              <PencilLine />
              说点什么...
            </span>
            <Heart />赞<Star />
            收藏
            <MessageCircle />
            评论
          </div>
        </>
      )}
    </Phone>
  )
}

export function WechatPhone({
  title,
  author,
  brand,
  summary,
  original,
  day,
  body,
  theme,
  lead,
  square,
}: Article) {
  const [feed, setFeed] = useState(false)
  const account = brand || '我的公众号'
  return (
    <Phone scenes={['文章阅读页', '订阅号消息流']} second={feed} change={setFeed}>
      {feed ? (
        <>
          <div className="ph-wechatbar">
            <ChevronLeft />
            <b>订阅号消息</b>
            <Menu />
          </div>
          <div className="ph-scroll ph-subscriptions" tabIndex={0}>
            <div className="ph-message">
              <div className="ph-message-brand">
                <Avatar name={account} />
                <b>{account}</b>
                <time>{day}</time>
                <Ellipsis />
              </div>
              <button
                className="ph-lead"
                type="button"
                onClick={() => setFeed(false)}
                aria-label="阅读头条"
              >
                {lead ? (
                  <img src={lead} alt="头条封面" />
                ) : (
                  <span className="ph-blank">
                    <ImageIcon />
                    头条封面待生成
                  </span>
                )}
                <strong>{title}</strong>
              </button>
              {summary && <p>{summary}</p>}
              <button
                className="ph-square"
                type="button"
                onClick={() => setFeed(false)}
                aria-label="阅读次条"
              >
                <strong>{title}</strong>
                {square ? (
                  <img src={square} alt="次条封面" />
                ) : (
                  <span className="ph-blank">
                    <ImageIcon />
                    待生成
                  </span>
                )}
              </button>
            </div>
            <div className="ph-caption">同一篇文章的头条与次条展示效果</div>
          </div>
        </>
      ) : (
        <>
          <div className="ph-wechatbar ph-reading-bar">
            <button type="button" aria-label="返回订阅号消息流" onClick={() => setFeed(true)}>
              <X />
            </button>
            <Ellipsis />
          </div>
          <div className="ph-scroll ph-read" tabIndex={0} aria-label="公众号文章">
            <h2>{title}</h2>
            <div className="ph-meta">
              {original && <span className="ph-original">原创</span>}
              {author && <span>{author}</span>}
              <b>{account}</b>
              <time>{day}</time>
              <span>
                <Headphones />
                听全文
              </span>
            </div>
            <WechatArticle theme={theme} body={body} />
            <div className="ph-read-end">
              <span>阅读</span>
              <Eye />
              在看
              <ThumbsUp />赞
            </div>
          </div>
          <div className="ph-reader-actions" aria-hidden="true">
            <Avatar name={account} />
            <b>{account}</b>
            <span>
              <ThumbsUp />赞
            </span>
            <span>
              <Forward />
              分享
            </span>
            <span>
              <Heart />
              在看
            </span>
            <span>
              <MessageSquare />
              留言
            </span>
          </div>
        </>
      )}
    </Phone>
  )
}
