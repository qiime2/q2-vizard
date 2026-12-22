# ----------------------------------------------------------------------------
# Copyright (c) 2023-2026, QIIME 2 development team.
#
# Distributed under the terms of the Modified BSD License.
#
# The full license is in the file LICENSE, distributed with this software.
# ----------------------------------------------------------------------------

import os
import tempfile
import pandas as pd

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.options import Options as ChromeOptions
from selenium.webdriver.firefox.options import Options as FirefoxOptions
from selenium.webdriver.support.ui import Select

from qiime2 import Metadata
from qiime2.plugin.testing import TestPluginBase

from q2_vizard.tests.test_util import skip_browser_tests_on_linux_arm
from q2_vizard.scatterplot import (_scatterplot_prep, scatterplot_2d,
                                   scatterplot_correlation)


class TestScatterplot(TestPluginBase):
    package = 'q2_vizard.tests'

    def setUp(self):
        super().setUp()

        md_index = pd.Index(['sample1', 'sample2', 'sample3',
                             'sample4', 'sample5', 'sample6'],
                            name='sample-id')
        data = [
            [1, 'foo', 5, 'leftpalm', 33, 0.1, 0.01],
            [2, 'foo', 10, 'rightfoot', 66, 0.3, 0.03],
            [3, 'bar', 15, 'gut', 55, -0.2, 0.02],
            [4, 'bar', 20, 'rightfoot', 44, -0.7, 0.033],
            [5, 'baz', 25, 'leftpalm', 77, 0, 0.025],
            [6, 'baz', 30, 'gut', 22, 0.7, -0.05]
        ]
        self.md = Metadata(pd.DataFrame(
            data=data, index=md_index, dtype=object,
            columns=['A', 'foobar', 'B', 'bodysite', 'Z', 'C', 'F']))

        # color_by & palette cases, shared by both scatterplots
        # (color encoding doesn't depend on the xy measures)
        # exp_fill is always wrt sample1
        # continuousPalettes use rgb() syntax & discrete uses hex code
        self.color_cases = {
            # no color_by or palette inputs
            # first color in category10 is blue
            'defaults': dict(
                color_by=None,
                exp_color_measure='legendDefault',
                exp_discrete='category10', exp_continuous='Viridis',
                exp_palette_type='discretePalette',
                exp_fill='#1f77b4'),
            # categorical color_by without palette input
            # sample1 is 'foo' -> 3rd of sorted [bar, baz, foo]
            # third color in category10 is green
            'color_by_categorical': dict(
                color_by='foobar',
                exp_color_measure='foobar',
                exp_discrete='category10', exp_continuous='Viridis',
                exp_palette_type='discretePalette',
                exp_fill='#2ca02c'),
            # numeric color_by without palette input
            # sample1 is first in sorted 'A' values
            # first color in Viridis is dark purple
            'color_by_numeric': dict(
                color_by='A',
                exp_color_measure='A',
                exp_discrete='category10', exp_continuous='Viridis',
                exp_palette_type='continuousPalette',
                exp_fill='rgb(68, 1, 84)'),
            # no color_by with discretePalette input
            # foobar becomes the default color_by & sample1 is 3rd sorted
            # same structure as color_by_categorical case
            # third color in category20 is orange
            'discrete_palette': dict(
                color_by=None, discrete_color_palette='category20',
                exp_color_measure='foobar',
                exp_discrete='category20', exp_continuous='Viridis',
                exp_palette_type='discretePalette',
                exp_fill='#ff7f0e'),
            # no color_by with continuousPalette input
            # same structure as color_by_numeric case (sample1 is first in 'A')
            # first color in Cividis is dark blue
            'continuous_palette': dict(
                color_by=None, continuous_color_palette='Cividis',
                exp_color_measure='A',
                exp_discrete='category10', exp_continuous='Cividis',
                exp_palette_type='continuousPalette',
                exp_fill='rgb(0, 32, 81)'),
            # categorical color_by with discretePalette
            # sample1 is 'leftpalm' -> 2nd of sorted [gut, leftpalm, rightfoot]
            # second color in category20 is light blue
            'color_by_categorical_with_palette': dict(
                color_by='bodysite', discrete_color_palette='category20',
                exp_color_measure='bodysite',
                exp_discrete='category20', exp_continuous='Viridis',
                exp_palette_type='discretePalette',
                exp_fill='#aec7e8'),
            # numeric color_by with continuousPalette
            # same structure as continuous_palette (sample1 is first in 'B')
            # first color in Cividis is dark blue
            # scales are slightly different because of 'nice=true' in vega spec
            'color_by_numeric_with_palette': dict(
                color_by='B', continuous_color_palette='Cividis',
                exp_color_measure='B',
                exp_discrete='category10', exp_continuous='Cividis',
                exp_palette_type='continuousPalette',
                exp_fill='rgb(0, 39, 95)'),
        }

        # x/y for scatterplot_2d: default case leaves x/y unset,
        # every other case uses chosen x/y measures
        xy_default = dict(x_measure=None, y_measure=None,
                          exp_x_measure='A', exp_y_measure='A',
                          exp_x_mark='1', exp_y_mark='1')
        xy_chosen = dict(x_measure='B', y_measure='Z',
                         exp_x_measure='B', exp_y_measure='Z',
                         exp_x_mark='5', exp_y_mark='33')

        self.test_cases = self._build_cases(xy_default, xy_chosen)

    def _build_cases(self, xy_default, xy_chosen):
        return {
            name: {**(xy_default if name == 'defaults' else xy_chosen),
                   **color_case}
            for name, color_case in self.color_cases.items()
        }

    # utility method that will run all checks for each scatterplot method
    # used in browser tests under each child class (firefox & chrome supported)
    def _selenium_scatterplot_test(self, driver, plot_method, *,
                                   x_measure, y_measure, color_by,
                                   exp_x_mark, exp_y_mark,
                                   exp_x_measure, exp_y_measure,
                                   exp_color_measure, exp_discrete,
                                   exp_continuous, exp_palette_type, exp_fill,
                                   discrete_color_palette=None,
                                   continuous_color_palette=None):
        exp_marks_len = self.md.id_count
        exp_mark_id = 'sample1'

        with tempfile.TemporaryDirectory() as output_dir:
            plot_method(
                output_dir=output_dir, metadata=self.md,
                x_measure=x_measure, y_measure=y_measure,
                color_by=color_by,
                discrete_color_palette=discrete_color_palette,
                continuous_color_palette=continuous_color_palette
            )

            driver.get(f"file://{os.path.join(output_dir, 'index.html')}")

            # test that we get the expected value in each dropdown
            # uses the option's value rather than `.text`, because one
            # palette dropdown is always hidden & selenium returns ''
            # for the text of hidden elements
            def _dropdown_util(field, exp):
                dropdown = Select(driver.find_element(By.NAME, field))
                selected = dropdown.first_selected_option
                self.assertEqual(selected.get_attribute('value'), exp)

            dropdown_fields = [
                ('xField', exp_x_measure),
                ('yField', exp_y_measure),
                ('colorBy', exp_color_measure),
                ('discretePalette', exp_discrete),
                ('continuousPalette', exp_continuous)
            ]

            for field_name, expected_value in dropdown_fields:
                _dropdown_util(field=field_name, exp=expected_value)

            # test that only the palette dropdown matching the colorBy
            # column type is visible
            for palette in ('discretePalette', 'continuousPalette'):
                shown = driver.find_element(By.NAME, palette).is_displayed()
                self.assertEqual(shown, palette == exp_palette_type,
                                 f'unexpected visibility for {palette}')

            # test that our axes match the dropdown values
            axis_elements = \
                driver.find_elements(By.CSS_SELECTOR,
                                     'g.mark-group.role-axis')
            self.assertEqual(len(axis_elements), 2)

            for _, axis in enumerate(axis_elements):
                label = axis.get_attribute('aria-label')
                if 'X-axis' in label:
                    self.assertIn(f"axis titled '{exp_x_measure}'", label)
                elif 'Y-axis' in label:
                    self.assertIn(f"axis titled '{exp_y_measure}'", label)
                else:
                    raise ValueError(f'Unexpected axis element {label} found.')

            # test that the legend contains the correct group
            # both the categorical & the numeric legend are always rendered,
            # but only the one matching the colorBy column is titled
            legend_elements = \
                driver.find_elements(By.CSS_SELECTOR,
                                     'g.mark-group.role-legend')
            self.assertEqual(len(legend_elements), 2)

            labels = [legend.get_attribute('aria-label')
                      for legend in legend_elements]
            titled = [label for label in labels
                      if f"legend titled '{exp_color_measure}'" in label]
            self.assertEqual(len(titled), 1)

            # test that we have the correct number of marks
            # and that a mark is where we expect it to be
            mark_elements = \
                driver.find_elements(By.CSS_SELECTOR,
                                     'g.mark-symbol.role-mark.marks > path')
            self.assertEqual(exp_marks_len, len(mark_elements))

            mark_element_0 = mark_elements[0]
            mark_id = mark_element_0.get_attribute('data-id')
            mark_x = mark_element_0.get_attribute('data-x')
            mark_y = mark_element_0.get_attribute('data-y')

            self.assertEqual(mark_id, exp_mark_id)
            self.assertEqual(mark_x, exp_x_mark)
            self.assertEqual(mark_y, exp_y_mark)

            # test that the selected palette actually reached the color scale
            self.assertEqual(mark_element_0.get_attribute('fill'), exp_fill)


class TestScatterplotPrepMethod(TestScatterplot):
    # no inputs; group_dropdown_default should be legendDefault
    # with a discrete selection of category10
    # and a continuous selection of Viridis
    def test_defaults(self):
        (_, _, _, _, group_dropdown_default, discrete_selection,
         continuous_selection) = _scatterplot_prep(metadata=self.md)

        self.assertEqual(group_dropdown_default, 'legendDefault')
        self.assertEqual(discrete_selection, 'category10')
        self.assertEqual(continuous_selection, 'Viridis')

    def test_no_color_by_with_discrete_palette_type(self):
        _, _, _, _, group_dropdown_default, discrete_selection, _ = \
            _scatterplot_prep(metadata=self.md,
                              discrete_color_palette='category20')

        self.assertEqual(group_dropdown_default, 'foobar')
        self.assertEqual(discrete_selection, 'category20')

    def test_no_color_by_with_continuous_selection(self):
        _, _, _, _, group_dropdown_default, _, continuous_selection = \
            _scatterplot_prep(metadata=self.md,
                              continuous_color_palette='Cividis')

        self.assertEqual(group_dropdown_default, 'A')
        self.assertEqual(continuous_selection, 'Cividis')

    def test_color_by_retained_with_palette_defaults(self):
        (_, _, _, _, group_dropdown_default, discrete_selection,
         continuous_selection) = _scatterplot_prep(metadata=self.md,
                                                   color_by='bodysite')

        self.assertEqual(group_dropdown_default, 'bodysite')
        self.assertEqual(discrete_selection, 'category10')
        self.assertEqual(continuous_selection, 'Viridis')

    def test_color_by_retained_with_discrete_palette_type(self):
        _, _, _, _, group_dropdown_default, discrete_selection, _ = \
            _scatterplot_prep(metadata=self.md, color_by='bodysite',
                              discrete_color_palette='category20')

        self.assertEqual(group_dropdown_default, 'bodysite')
        self.assertEqual(discrete_selection, 'category20')

    def test_color_by_retained_with_continuous_palette_type(self):
        _, _, _, _, group_dropdown_default, _, continuous_selection = \
            _scatterplot_prep(metadata=self.md, color_by='B',
                              continuous_color_palette='Cividis')

        self.assertEqual(group_dropdown_default, 'B')
        self.assertEqual(continuous_selection, 'Cividis')

    # checks for utils moved into prep method (x/y & color_by validation)
    def test_error_on_categorical_xy_measure(self):
        for measure in ['x_measure', 'y_measure']:
            with self.subTest(measure=measure):
                with self.assertRaisesRegex(
                    TypeError, r'not.*NumericMetadataColumn'
                ):
                    _scatterplot_prep(metadata=self.md, **{measure: 'foobar'})

    def test_error_on_invalid_color_by(self):
        with self.assertRaisesRegex(ValueError, r'.*not found as a column.*'):
            _scatterplot_prep(metadata=self.md, color_by='notacolumn')

    def test_error_on_discrete_and_continuous_palettes(self):
        with self.assertRaisesRegex(
            ValueError, 'Only one of `discrete_color_palette` and'
            ' `continuous_color_palette` can be chosen.'
        ):
            _scatterplot_prep(metadata=self.md,
                              discrete_color_palette='category10',
                              continuous_color_palette='Viridis')

    def test_error_on_categorical_color_by_and_continuous_palette(self):
        with self.assertRaisesRegex(
            ValueError, 'The selected `color_by` measure contains'
            ' discrete values, but a palette was chosen from'
            r' the `continuous_color_palette` scale.*'
        ):
            _scatterplot_prep(metadata=self.md, color_by='foobar',
                              continuous_color_palette='Viridis')

    def test_error_on_numeric_color_by_and_discrete_palette(self):
        with self.assertRaisesRegex(
            ValueError, 'The selected `color_by` measure contains'
            ' continuous values, but a palette was chosen'
            r' from the `discrete_color_palette` scale.*'
        ):
            _scatterplot_prep(metadata=self.md, color_by='A',
                              discrete_color_palette='category10')

    def test_error_on_discrete_palette_with_no_categorical_cols(self):
        md_index = pd.Index(['sample1', 'sample2'], name='sample-id')
        data = [
            [1, 5, 33, 0.1, 0.01],
            [2, 10, 66, 0.3, 0.03],
        ]
        md_numeric = Metadata(pd.DataFrame(
            data=data, index=md_index, dtype=object,
            columns=['A', 'B', 'Z', 'C', 'F']))

        with self.assertRaisesRegex(
            ValueError, 'A `discrete_color_palette` was chosen but'
            ' there are no categorical metadata columns'
            ' present in the data.'
        ):
            _scatterplot_prep(metadata=md_numeric,
                              discrete_color_palette='category10')


class TestScatterplot2D(TestScatterplot):
    def _run_browser_checks(self, driver):
        # saves someone a headache in the future if this is ever empty
        self.assertGreater(len(self.test_cases), 0)

        for name, case in self.test_cases.items():
            with self.subTest(case=name):
                self._selenium_scatterplot_test(
                    driver, scatterplot_2d, **case)

    # run selenium checks with a chrome driver
    @skip_browser_tests_on_linux_arm
    def test_scatterplot_2d_chrome(self):
        chrome_options = ChromeOptions()
        chrome_options.add_argument('-headless')

        with webdriver.Chrome(options=chrome_options) as driver:
            self._run_browser_checks(driver)

    # run selenium checks with a firefox driver
    @skip_browser_tests_on_linux_arm
    def test_scatterplot_2d_firefox(self):
        firefox_options = FirefoxOptions()
        firefox_options.add_argument('-headless')

        with webdriver.Firefox(options=firefox_options) as driver:
            self._run_browser_checks(driver)


class TestScatterplotCorrelation(TestScatterplot):
    def setUp(self):
        super().setUp()

        # C & F are the only columns in range [-1, 1]
        # both fall back to the first in-range column (C)
        xy_default = dict(x_measure=None, y_measure=None,
                          exp_x_measure='C', exp_y_measure='C',
                          exp_x_mark='0.1', exp_y_mark='0.1')
        xy_chosen = dict(x_measure='C', y_measure='F',
                         exp_x_measure='C', exp_y_measure='F',
                         exp_x_mark='0.1', exp_y_mark='0.01')

        self.correlation_test_cases = \
            self._build_cases(xy_default, xy_chosen)

    # validate error handling within the actual method
    def test_x_measure_not_within_bounds(self):
        with tempfile.TemporaryDirectory() as output_dir:
            with self.assertRaisesRegex(
                ValueError, 'B values not bounded within range'
            ):
                scatterplot_correlation(output_dir=output_dir,
                                        metadata=self.md,
                                        x_measure='B', y_measure='C')

    def test_y_measure_not_within_bounds(self):
        with tempfile.TemporaryDirectory() as output_dir:
            with self.assertRaisesRegex(
                ValueError, 'Z values not bounded within range'
            ):
                scatterplot_correlation(output_dir=output_dir,
                                        metadata=self.md,
                                        x_measure='C', y_measure='Z')

    def test_no_numeric_measures_within_bounds(self):
        md_index = pd.Index(['sample1', 'sample2', 'sample3'],
                            name='sample-id')
        data = [
            [1, 'foo', 5],
            [2, 'foo', 10],
            [3, 'bar', 15]
        ]
        md = Metadata(pd.DataFrame(
            data=data, index=md_index, dtype=object,
            columns=['A', 'foobar', 'B']))

        with tempfile.TemporaryDirectory() as output_dir:
            with self.assertRaisesRegex(
                ValueError, 'None of the numeric columns in your metadata'
            ):
                scatterplot_correlation(output_dir=output_dir, metadata=md)

    # utility method for the checks that are unique to the correlation plot,
    # run after the shared checks in `_selenium_scatterplot_test`
    def _selenium_correlation_test(self, driver, exp_marks_len):
        # test that both correlation circles are drawn, and that the
        # `correlationCircles` signal controls their opacity
        circle_selectors = [
            'g.mark-arc.role-mark.correlation_circle_radius_0_5 > path',
            'g.mark-arc.role-mark.correlation_circle_radius_1 > path'
        ]

        circle_elements = [driver.find_element(By.CSS_SELECTOR, selector)
                           for selector in circle_selectors]
        self.assertEqual(len(circle_elements), 2)

        def _circle_opacity_util(exp):
            for circle in circle_elements:
                self.assertEqual(circle.get_attribute('opacity'), exp)

        toggle = driver.find_element(By.NAME, 'correlationCircles')

        # the signal is checked by default, so the circles start visible
        self.assertTrue(toggle.is_selected())
        _circle_opacity_util(exp='1')

        # signal unchecked updates the opacity to zero
        toggle.click()
        self.assertFalse(toggle.is_selected())
        _circle_opacity_util(exp='0')

        # test that every plotted mark falls within range [-1, 1] on both axes
        mark_elements = \
            driver.find_elements(By.CSS_SELECTOR,
                                 'g.mark-symbol.role-mark.marks > path')
        self.assertEqual(exp_marks_len, len(mark_elements))

        for mark in mark_elements:
            mark_id = mark.get_attribute('data-id')
            mark_x = float(mark.get_attribute('data-x'))
            mark_y = float(mark.get_attribute('data-y'))

            for axis, value in [('x', mark_x), ('y', mark_y)]:
                self.assertGreaterEqual(
                    value, -1,
                    f'{axis} value {value} for mark {mark_id} is below -1.')
                self.assertLessEqual(
                    value, 1,
                    f'{axis} value {value} for mark {mark_id} is above 1.')

        # test that the dashed center lines are drawn at x=0 & y=0
        # the xy domains are symmetrical around 0, so the center lines are
        # at 0 when each one crosses the midpoint of the other
        x_line = \
            driver.find_element(By.CSS_SELECTOR,
                                'g.mark-rule.role-mark.x_line_center > line')
        y_line = \
            driver.find_element(By.CSS_SELECTOR,
                                'g.mark-rule.role-mark.y_line_center > line')

        x_line_rect = x_line.rect
        y_line_rect = y_line.rect

        # each center line is straight - the horizontal one has no height,
        # and the vertical one has no width
        self.assertAlmostEqual(x_line_rect['height'], 0, delta=1)
        self.assertAlmostEqual(y_line_rect['width'], 0, delta=1)

        # the vertical line sits at the horizontal midpoint of the
        # horizontal line, and vice versa
        self.assertAlmostEqual(
            y_line_rect['x'],
            x_line_rect['x'] + x_line_rect['width'] / 2, delta=1)
        self.assertAlmostEqual(
            x_line_rect['y'],
            y_line_rect['y'] + y_line_rect['height'] / 2, delta=1)

    def _run_browser_checks(self, driver):
        # saves someone a headache in the future if this is ever empty
        self.assertGreater(len(self.correlation_test_cases), 0)

        for name, case in self.correlation_test_cases.items():
            with self.subTest(case=name):
                self._selenium_scatterplot_test(
                    driver, scatterplot_correlation, **case)

                self._selenium_correlation_test(driver, self.md.id_count)

    # run selenium checks with a chrome driver
    @skip_browser_tests_on_linux_arm
    def test_scatterplot_correlation_chrome(self):
        chrome_options = ChromeOptions()
        chrome_options.add_argument('-headless')

        with webdriver.Chrome(options=chrome_options) as driver:
            self._run_browser_checks(driver)

    # run selenium checks with a firefox driver
    @skip_browser_tests_on_linux_arm
    def test_scatterplot_correlation_firefox(self):
        firefox_options = FirefoxOptions()
        firefox_options.add_argument('-headless')

        with webdriver.Firefox(options=firefox_options) as driver:
            self._run_browser_checks(driver)
