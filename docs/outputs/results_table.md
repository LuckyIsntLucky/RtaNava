| approach | matches oracle | wrong CONTINUE | unnecessary caution | missed stale tests | tests rerun / full-suite total | overwrites | attribution | explanations ok |
|---|---|---|---|---|---|---|---|---|
| git | 26/41 | 3/32 | 9/33 | 6/67 | 379/509 | 0/3 | n/a | n/a |
| composition | 28/41 | 8/32 | 3/33 | 11/67 | 53/509 | 0/3 | n/a | n/a |
| changeguard | 39/41 | 1/32 | 0/33 | 1/67 | 104/509 | 0/3 | 44/48 | 37/41 |
| changeguard-r1 | 38/41 | 1/32 | 1/33 | 1/67 | 104/509 | 0/3 | 44/48 | 33/41 |

Recording overhead (changeguard): {'coverage_test_run_seconds_mean': 0.404, 'plain_test_run_seconds_mean': 0.333, 'decide_seconds_median': 0.00657}

| scenario | oracle | git | composition | changeguard | changeguard-r1 |
|---|---|---|---|---|---|
| 01_read_changed_auth_admins | REVALIDATE | REVALIDATE | REVALIDATE | REVALIDATE | REVALIDATE |
| 01_read_changed_base_price_body | REVALIDATE | REVALIDATE | REVALIDATE | REVALIDATE | REVALIDATE |
| 01_read_changed_comment_only | CONTINUE | REVALIDATE | REVALIDATE | CONTINUE | REVALIDATE |
| 01_read_changed_constants_whole | REVALIDATE | REVALIDATE | REVALIDATE | REVALIDATE | REVALIDATE |
| 01_read_changed_discount_other_symbol | REVALIDATE | REVALIDATE | REVALIDATE | REVALIDATE | REVALIDATE |
| 01_read_changed_format_money | REVALIDATE | REVALIDATE | REVALIDATE | REVALIDATE | REVALIDATE |
| 01_read_changed_inventory_other_symbol | REVALIDATE | REVALIDATE | REVALIDATE | REVALIDATE | REVALIDATE |
| 01_read_changed_tax_rate | REVALIDATE | REVALIDATE | REVALIDATE | REVALIDATE | REVALIDATE |
| 02_untested_edit_edit_after_tests | REVALIDATE | CONTINUE | CONTINUE | REVALIDATE | REVALIDATE |
| 02_untested_edit_partial_tests_notes | REVALIDATE | REVALIDATE | CONTINUE | REVALIDATE | REVALIDATE |
| 02_untested_edit_untested_plus_dep | REVALIDATE | REVALIDATE | REVALIDATE | REVALIDATE | REVALIDATE |
| 03_test_dep_changed_base_price_body | REVALIDATE | REVALIDATE | REVALIDATE | REVALIDATE | REVALIDATE |
| 03_test_dep_changed_conftest_pen_price | REVALIDATE | REVALIDATE | REVALIDATE | REVALIDATE | REVALIDATE |
| 03_test_dep_changed_constants_max_items | REVALIDATE | REVALIDATE | CONTINUE | REVALIDATE | REVALIDATE |
| 03_test_dep_changed_discount_value | REVALIDATE | REVALIDATE | REVALIDATE | REVALIDATE | REVALIDATE |
| 03_test_dep_changed_inventory_stock | REVALIDATE | REVALIDATE | REVALIDATE | REVALIDATE | REVALIDATE |
| 03_test_dep_changed_loyalty_json | REVALIDATE | REVALIDATE | CONTINUE | CONTINUE | CONTINUE |
| 03_test_dep_changed_payment_card_len | REVALIDATE | REVALIDATE | REVALIDATE | REVALIDATE | REVALIDATE |
| 03_test_dep_changed_tax_rate | REVALIDATE | REVALIDATE | REVALIDATE | REVALIDATE | REVALIDATE |
| 04_overlap_auth_disjoint | REVALIDATE | ESCALATE | ESCALATE | REVALIDATE | REVALIDATE |
| 04_overlap_other_file | REVALIDATE | REVALIDATE | REVALIDATE | REVALIDATE | REVALIDATE |
| 04_overlap_same_file_disjoint | REVALIDATE | ESCALATE | ESCALATE | REVALIDATE | REVALIDATE |
| 04_overlap_same_symbol | ESCALATE | ESCALATE | ESCALATE | ESCALATE | ESCALATE |
| 05_revert_dup_duplicate | CONTINUE | CONTINUE | CONTINUE | CONTINUE | CONTINUE |
| 05_revert_dup_revert | ESCALATE | ESCALATE | ESCALATE | ESCALATE | ESCALATE |
| 05_revert_dup_revert_utils | ESCALATE | ESCALATE | ESCALATE | ESCALATE | ESCALATE |
| 06_unobserved_flagged | ESCALATE | CONTINUE | CONTINUE | ESCALATE | ESCALATE |
| 06_unobserved_silent | ESCALATE | CONTINUE | CONTINUE | REVALIDATE | REVALIDATE |
| 07_irrelevant_format_blank_lines | CONTINUE | REVALIDATE | CONTINUE | CONTINUE | CONTINUE |
| 07_irrelevant_no_change | CONTINUE | CONTINUE | CONTINUE | CONTINUE | CONTINUE |
| 07_irrelevant_notes | CONTINUE | REVALIDATE | CONTINUE | CONTINUE | CONTINUE |
| 07_irrelevant_unrelated_inventory | CONTINUE | REVALIDATE | CONTINUE | CONTINUE | CONTINUE |
| 07_irrelevant_unrelated_partial | CONTINUE | REVALIDATE | CONTINUE | CONTINUE | CONTINUE |
| 08_new_deleted_deleted_tested | REVALIDATE | REVALIDATE | CONTINUE | REVALIDATE | REVALIDATE |
| 08_new_deleted_deleted_unrelated | CONTINUE | REVALIDATE | CONTINUE | CONTINUE | CONTINUE |
| 08_new_deleted_new_file | CONTINUE | REVALIDATE | CONTINUE | CONTINUE | CONTINUE |
| 09_multi_five_changes | REVALIDATE | REVALIDATE | REVALIDATE | REVALIDATE | REVALIDATE |
| 09_multi_six_changes | ESCALATE | REVALIDATE | REVALIDATE | ESCALATE | ESCALATE |
| 09_multi_two_changes | REVALIDATE | REVALIDATE | REVALIDATE | REVALIDATE | REVALIDATE |
| 10_incomplete_ledger_late_start_change | ESCALATE | REVALIDATE | REVALIDATE | ESCALATE | ESCALATE |
| 10_incomplete_ledger_late_start_notes | ESCALATE | REVALIDATE | CONTINUE | ESCALATE | ESCALATE |
