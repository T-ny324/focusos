import { describe, expect, it } from 'vitest'
import { addTopics, normaliseTopic, normaliseTopics, parseTopicInput } from './topics'

describe('normaliseTopic (mirrors backend topics.normalise_topic)', () => {
  it('lower-cases and trims', () => {
    expect(normaliseTopic('  Markov Chains ')).toBe('markov-chains')
  })
  it('turns spaces and underscores into hyphens', () => {
    expect(normaliseTopic('two_pointers')).toBe('two-pointers')
    expect(normaliseTopic('conditional   prob')).toBe('conditional-prob')
    expect(normaliseTopic('a _ b')).toBe('a-b')
  })
  it('drops disallowed characters before collapsing hyphens', () => {
    expect(normaliseTopic('dp / graphs')).toBe('dp-graphs')
    expect(normaliseTopic("Bayes' rule!")).toBe('bayes-rule')
    expect(normaliseTopic('C++')).toBe('c')
  })
  it('collapses repeated hyphens and trims them at the ends', () => {
    expect(normaliseTopic('--dp--graphs--')).toBe('dp-graphs')
    expect(normaliseTopic('-')).toBe('')
  })
  it('keeps digits', () => {
    expect(normaliseTopic('Problem 42')).toBe('problem-42')
  })
  it('returns "" when nothing survives', () => {
    expect(normaliseTopic('')).toBe('')
    expect(normaliseTopic('   ')).toBe('')
    expect(normaliseTopic('!!!')).toBe('')
  })
})

describe('normaliseTopics', () => {
  it('drops empties and de-duplicates keeping first occurrence', () => {
    expect(normaliseTopics(['DP', '', 'dp', ' Graphs ', 'graphs', '!!'])).toEqual(['dp', 'graphs'])
  })
})

describe('parseTopicInput', () => {
  it('splits on commas', () => {
    expect(parseTopicInput('dp, Two Pointers,,graphs')).toEqual(['dp', 'two-pointers', 'graphs'])
  })
})

describe('addTopics', () => {
  it('appends new normalised tags', () => {
    expect(addTopics(['dp'], 'Graphs, dp')).toEqual(['dp', 'graphs'])
  })
  it('returns the same instance when nothing was added', () => {
    const tags = ['dp', 'graphs']
    expect(addTopics(tags, ' DP ')).toBe(tags)
    expect(addTopics(tags, '')).toBe(tags)
  })
})
