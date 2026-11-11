import unittest

from groupmeet.scheduling import recommend


class SchedulingTests(unittest.TestCase):
    def test_required_people_must_be_free_for_the_whole_window(self):
        ranges = [dict(date='2026-11-12', start='14:00', end='16:00')]
        result = recommend(ranges, 60, [1,2,3], [1,2], {
            1: {'2026-11-12':['14:00','14:30','15:00','15:30']},
            2: {'2026-11-12':['14:00','14:30','15:30']},
            3: None})
        self.assertEqual([w['start'] for w in result['formal']], ['14:00'])
        self.assertEqual(result['formal'][0]['available_count'], 2)
        self.assertEqual(result['formal'][0]['states'][3], 'unfilled')
        self.assertEqual(result['coordination'], [])

    def test_coordination_example_and_update_to_formal(self):
        days = ['2026-11-16','2026-11-17','2026-11-18']
        ranges = [dict(date=d,start=s,end=e) for d,s,e in
                  zip(days,['14:00','15:00','16:00'],['15:00','16:00','17:00'])]
        free = {i: {days[0]:['14:00','14:30'],days[1]:['15:00','15:30'],days[2]:['16:00','16:30']}
                for i in range(1,9)}
        free[2][days[0]]=[]  # reporter unavailable Monday
        free[1][days[1]]=[]  # teacher unavailable Tuesday
        free[3][days[1]]=[]  # ordinary member unavailable Tuesday
        free[1][days[2]]=[]  # teacher unavailable Wednesday
        result = recommend(ranges,60,range(1,9),[1,2],free)
        self.assertEqual(result['formal'], [])
        self.assertEqual([w['date'] for w in result['coordination']], [days[0],days[2],days[1]])
        self.assertEqual([w['available_count'] for w in result['coordination']], [7,7,6])
        free[1][days[1]]=['15:00','15:30']
        result = recommend(ranges,60,range(1,9),[1,2],free)
        self.assertEqual([w['date'] for w in result['formal']], [days[1]])
        self.assertEqual(result['formal'][0]['available_count'],7)

    def test_unfilled_is_distinct_from_conflict_and_no_fake_candidate(self):
        blocks = [dict(date='2026-11-12',start='14:00',end='17:00')]
        result = recommend(blocks,60,[1,2],[1,2],{1:None,2:{}})
        self.assertEqual(result['formal'],[])
        self.assertEqual(len(result['coordination']),3)
        for window in result['coordination']:
            self.assertEqual(window['required_unfilled'],[1])
            self.assertEqual(window['required_conflicts'],[2])

    def test_no_cross_day_or_gap_window_and_no_duplicate_overlapping_window(self):
        blocks = [dict(date='2026-11-12',start='23:30',end='24:00'),
                  dict(date='2026-11-13',start='00:00',end='00:30')]
        result = recommend(blocks,60,[1],[1],{1:{'2026-11-12':['23:30'],'2026-11-13':['00:00']}})
        self.assertEqual(result['formal'],[])
        self.assertEqual(result['coordination'],[])
        blocks = [dict(date='2026-11-12',start='14:00',end='14:30'),
                  dict(date='2026-11-12',start='15:00',end='15:30')]
        self.assertEqual(recommend(blocks,60,[1],[],{})['coordination'],[])
        blocks = [dict(date='2026-11-12',start='14:00',end='15:00')]*2
        self.assertEqual(len(recommend(blocks,60,[1],[],{})['formal']),1)

    def test_sort_by_available_then_start_and_empty_cases(self):
        blocks = [dict(date='2026-11-12',start='14:00',end='16:00')]
        result = recommend(blocks,30,[1,2],[],{1:{'2026-11-12':['15:00','15:30']}})
        self.assertEqual([w['start'] for w in result['formal']], ['15:00','15:30','14:00','14:30'])
        self.assertEqual(recommend([],60,[1],[],{})['formal'],[])
        for duration in (0,-30,45,True):
            with self.assertRaises(ValueError): recommend(blocks,duration,[1],[],{})
        with self.assertRaises(ValueError): recommend(blocks,30,[1],[2],{})
        with self.assertRaises(ValueError): recommend(blocks,30,[1,1],[],{})


if __name__ == '__main__':
    unittest.main()
